"""Relais du flux temps réel de la Piste DATA vers le moteur D2 (DA7, mode « Data diffuse »).

Usage (depuis la racine du dépôt, les deux services étant démarrés) :
    python -m data.flux_bougies --instrument ES --horizon 1d

Le relais écoute `WebSocket /stream/{id}` de la Piste DATA et transmet chaque bougie NOUVELLE et CLÔTURÉE
à la route `POST /bougie/{id}` du service Quant, qui met à jour les indicateurs de façon incrémentale (D2).
Le calcul reste ainsi à un seul endroit ; le relais ne fait que trier.

Format confirmé par l'API Data 2.4.0 (2026-10-26, README_API.md) :
- `{"type": "snapshot", "bars": [...]}` à l'ouverture ;
- `{"type": "bars", "bars": [...]}` pour les bougies insérées, y compris celles rattrapées après une
  coupure (jamais deux fois sur une connexion, ordre non garanti) ;
- `heartbeat` toutes les 5 s ; `error` si la base est indisponible ;
- `alert` (API 2.6.0, par exemple `silence`) : journalisée ; le relais ne transmet de toute façon que des
  bougies reçues, donc rien n'est émis sur des données figées ;
- `revision` quand une bougie déjà stockée est corrigée. Une révision n'est PAS appliquée : l'état
  incrémental n'avance que dans le temps (D-026) ; elle est journalisée, et la corriger exige de
  rechauffer l'état depuis l'historique.
Une bougie seule ou une liste de bougies restent acceptées (format d'origine).

Clé d'accès (port réseau 8001 de l'API Data 2.6.0) : variable PISTE_DATA_API_KEY, passée en paramètre
`api_key` de l'URL du WebSocket et jamais journalisée.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from audit.logger import journaliser_decision
from contracts.schemas import Bougie
from data.repository import HORIZON_PAR_DEFAUT, TIMEFRAME_PAR_HORIZON, vers_bougie

# Durée d'une bougie par timeframe : une bougie n'est transmise qu'une fois cette durée écoulée depuis son
# horodatage d'ouverture (une bougie en cours changerait encore : l'utiliser serait une fuite du futur).
DUREE_PAR_TIMEFRAME = {
    "1D": timedelta(days=1),
    "1h": timedelta(hours=1),
    "1m": timedelta(minutes=1),
    "1s": timedelta(seconds=1),
}
DELAI_RECONNEXION_MAX_SECONDES = 30.0


def decoder_message(texte: str) -> list[dict]:
    """Bougies d'un message WebSocket ; liste vide pour un message de contrôle ou une révision."""
    contenu = json.loads(texte)
    if isinstance(contenu, dict) and isinstance(contenu.get("bars"), list):  # snapshot et bars (API 2.4.0)
        contenu = contenu["bars"]
    elements = contenu if isinstance(contenu, list) else [contenu]
    return [e for e in elements if isinstance(e, dict) and "close" in e]


def revision_du_message(texte: str) -> dict | None:
    """Détails à journaliser d'un message `revision` de l'API 2.4.0 ; None pour tout autre message."""
    contenu = json.loads(texte)
    if not isinstance(contenu, dict) or contenu.get("type") != "revision":
        return None
    barre = contenu.get("bar") or {}
    return {
        "revision_id": contenu.get("revision_id"),
        "horodatage": barre.get("timestamp"),
        "champs_modifies": contenu.get("changed_fields", []),
        "action": "non_appliquee_rechauffe_necessaire",
    }


def alerte_du_message(texte: str) -> dict | None:
    """Détails à journaliser d'un message `alert` de l'API 2.6.0 ; None pour tout autre message."""
    contenu = json.loads(texte)
    if not isinstance(contenu, dict) or contenu.get("type") != "alert":
        return None
    return {"type_alerte": contenu.get("kind"), "message": contenu.get("message"),
            "horodatage_barre": contenu.get("bar_timestamp")}


def bougie_cloturee(bougie: Bougie, maintenant: datetime) -> bool:
    """Vrai si la période de la bougie est terminée (horodatage = ouverture de la période, en UTC)."""
    return bougie.timestamp + DUREE_PAR_TIMEFRAME[bougie.timeframe] <= maintenant


class FiltreFlux:
    """Ne laisse passer, pour UN instrument, que des bougies clôturées et strictement plus récentes."""

    def __init__(self, instrument_id: str, dernier_horodatage: datetime | None = None):
        """`dernier_horodatage` : dernière bougie déjà connue du service Quant (rien n'est rejoué avant)."""
        self.instrument_id = instrument_id
        self.dernier_horodatage = dernier_horodatage

    def motif_de_refus(self, bougie: Bougie, maintenant: datetime) -> str | None:
        """None si la bougie est acceptée (et devient la dernière connue), sinon le motif du refus."""
        if bougie.instrument_id != self.instrument_id:
            return "autre_instrument"
        if not bougie_cloturee(bougie, maintenant):
            return "non_cloturee"
        if self.dernier_horodatage is not None and bougie.timestamp <= self.dernier_horodatage:
            return "deja_recue_ou_plus_ancienne"
        self.dernier_horodatage = bougie.timestamp
        return None


def traiter_message(
    texte: str, filtre: FiltreFlux, horizon: str, maintenant: datetime
) -> tuple[list[Bougie], list[tuple[str, str]]]:
    """Bougies à transmettre (triées) et refus (horodatage, motif) pour un message reçu."""
    bougies = sorted(
        (vers_bougie(d, filtre.instrument_id, horizon) for d in decoder_message(texte)),
        key=lambda b: b.timestamp,
    )
    acceptees, refus = [], []
    for bougie in bougies:
        motif = filtre.motif_de_refus(bougie, maintenant)
        if motif is None:
            acceptees.append(bougie)
        else:
            refus.append((bougie.timestamp.isoformat(), motif))
    return acceptees, refus


def envoyeur_http(url_quant: str) -> Callable[[Bougie], Awaitable[int]]:
    """Transmet une bougie à `POST /bougie/{id}` du service Quant ; renvoie le code HTTP."""

    async def envoyer(bougie: Bougie) -> int:
        async with httpx.AsyncClient(timeout=10.0) as client:
            reponse = await client.post(
                f"{url_quant.rstrip('/')}/bougie/{bougie.instrument_id}", json=bougie.model_dump(mode="json")
            )
        return reponse.status_code

    return envoyer


def dernier_horodatage_quant(url_quant: str, instrument_id: str) -> datetime | None:
    """Horodatage de la dernière bougie connue du service Quant (`GET /signal/{id}`), pour ne rien rejouer."""
    reponse = httpx.get(f"{url_quant.rstrip('/')}/signal/{instrument_id}", timeout=30.0)
    reponse.raise_for_status()
    return datetime.fromisoformat(reponse.json()["timestamp"].replace("Z", "+00:00"))


async def relayer(
    url_flux: str,
    instrument_id: str,
    envoyer: Callable[[Bougie], Awaitable[int]],
    horizon: str = HORIZON_PAR_DEFAUT,
    dernier_horodatage: datetime | None = None,
    maintenant: Callable[[], datetime] = lambda: datetime.now(UTC),
    reconnecter: bool = True,
    cle: str | None = None,
) -> FiltreFlux:
    """Écoute `url_flux/stream/{id}` et transmet les bougies acceptées ; se reconnecte après une coupure."""
    if horizon not in TIMEFRAME_PAR_HORIZON:
        raise ValueError(f"Horizon inconnu : {horizon!r}.")
    filtre = FiltreFlux(instrument_id, dernier_horodatage)
    adresse = f"{url_flux.rstrip('/')}/stream/{instrument_id}?horizon={horizon}"
    if cle:
        adresse += "&api_key=" + quote(cle)
    delai = 1.0
    while True:
        try:
            async with connect(adresse) as connexion:
                delai = 1.0
                async for texte in connexion:
                    revision = revision_du_message(texte)
                    if revision is not None:
                        journaliser_decision("bougie_flux_revision", instrument_id, revision)
                    alerte = alerte_du_message(texte)
                    if alerte is not None:
                        journaliser_decision("flux_alerte", instrument_id, alerte)
                    acceptees, refus = traiter_message(texte, filtre, horizon, maintenant())
                    for horodatage, motif in refus:
                        journaliser_decision(
                            "bougie_flux_ignoree", instrument_id, {"horodatage": horodatage, "motif": motif}
                        )
                    for bougie in acceptees:
                        statut = await envoyer(bougie)
                        journaliser_decision(
                            "bougie_flux_transmise",
                            instrument_id,
                            {"horodatage": bougie.timestamp.isoformat(), "statut_quant": statut},
                        )
        except (ConnectionClosed, OSError) as erreur:
            journaliser_decision(
                "flux_bougies_coupure", instrument_id, {"type_erreur": type(erreur).__name__}
            )
        if not reconnecter:
            return filtre
        await asyncio.sleep(delai)
        delai = min(delai * 2, DELAI_RECONNEXION_MAX_SECONDES)


def main(arguments: list[str] | None = None) -> None:
    """Lance le relais entre la Piste DATA et le service Quant (adresses par variables d'environnement)."""
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("--instrument", default="ES")
    parseur.add_argument("--horizon", default=HORIZON_PAR_DEFAUT, choices=sorted(TIMEFRAME_PAR_HORIZON))
    options = parseur.parse_args(arguments)
    url_flux = os.getenv("PISTE_DATA_WS_URL", "ws://localhost:8001")
    url_quant = os.getenv("QUANT_API_URL", "http://localhost:8002")
    asyncio.run(
        relayer(
            url_flux,
            options.instrument,
            envoyeur_http(url_quant),
            options.horizon,
            dernier_horodatage_quant(url_quant, options.instrument),
            cle=os.getenv("PISTE_DATA_API_KEY") or None,
        )
    )


if __name__ == "__main__":
    main()
