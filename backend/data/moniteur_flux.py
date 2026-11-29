"""Moniteur du flux temps réel de la Piste DATA (contrat du flux, API Data 2.6.0, paquet du 06/11/2026).

Le moniteur écoute `WebSocket /stream/{id}?horizon=1s&snapshot=N` et rend visible, pour l'interface :
l'état de la connexion, la provenance des barres, les compteurs de contrôle et les indicateurs D2 calculés
de façon incrémentale sur ces barres.

Il est volontairement SÉPARÉ du signal officiel (D-051) :
- son état d'indicateurs est distinct de l'état journalier de `main.py` : une barre d'une seconde ne
  modifie jamais le signal quantitatif ni le paper-trading D8 ;
- il ne produit aucune décision et aucun ordre : c'est de la surveillance.

Règles du contrat appliquées :
- `snapshot` à l'ouverture, puis `bars` par micro-lots ; seules des barres clôturées sont envoyées ;
- clé unique (`timestamp`, `contract_instrument_id`) : une barre déjà vue est ignorée (cas de reconnexion) ;
- une barre plus ancienne que la dernière traitée (rattrapage) est comptée mais n'entre pas dans les
  indicateurs, qui n'avancent que dans le temps (D-026) ;
- `revision` : comptée et affichée, non appliquée (même règle que le relais, D-026) ;
- `alert` (par exemple `silence`) ou absence de barre depuis 15 s : signaux suspendus ;
- `source = databento_replay` : rejeu de données passées, jamais présenté comme des cotations en direct.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import quote

from pydantic import ValidationError
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from audit.logger import journaliser_decision
from data.repository import TIMEFRAME_PAR_HORIZON, vers_bougie
from indicators.incremental import EtatIndicateurs, mettre_a_jour

VARIABLE_ENV_URL_FLUX = "PISTE_DATA_WS_URL"
VARIABLE_ENV_CLE = "PISTE_DATA_API_KEY"  # jamais journalisée ni renvoyée par l'API
URL_FLUX_DEFAUT = "ws://127.0.0.1:8765"  # simulateur local du paquet Data (serveur_flux_local.py)
SILENCE_SECONDES = 15.0  # même seuil que l'alerte `silence` du serveur Data
TAILLE_TAMPON = 600  # 10 minutes de barres d'une seconde pour le graphique
TAILLE_JOURNAL = 30
DELAI_RECONNEXION_MAX_SECONDES = 30.0

LIBELLE_SOURCE = {
    "databento_replay": "Rejeu de données réelles passées : pas des cotations en direct",
    "databento": "Historique Databento",
    "databento_live": "Flux en direct Databento",
}


class MoniteurFlux:
    """État observable du flux pour UN instrument et UN horizon ; aucune entrée/sortie ici (testable seul)."""

    def __init__(self, instrument_id: str, horizon: str = "1s", taille_tampon: int = TAILLE_TAMPON):
        """Moniteur vide ; `taille_tampon` : nombre de barres gardées pour le graphique."""
        if horizon not in TIMEFRAME_PAR_HORIZON:
            raise ValueError(f"Horizon inconnu : {horizon!r} (attendu : {sorted(TIMEFRAME_PAR_HORIZON)}).")
        self.instrument_id = instrument_id
        self.horizon = horizon
        self.statut = "arrete"
        self.adresse_affichee: str | None = None
        self.compteurs = {
            "instantane": 0, "direct": 0, "doublons_ignores": 0, "en_retard_ignorees": 0,
            "hors_contrat": 0, "revisions": 0, "alertes": 0, "battements": 0, "erreurs_serveur": 0,
            "reconnexions": 0,
        }
        self.sources: dict[str, int] = {}
        self.points: deque[dict] = deque(maxlen=taille_tampon)
        self.journal: deque[dict] = deque(maxlen=TAILLE_JOURNAL)
        self._vues: set[tuple[str, object]] = set()
        self._etat = EtatIndicateurs()
        self.derniere_barre: dict | None = None
        self.derniere_reception: datetime | None = None
        self.dernier_battement: str | None = None
        self.derniere_alerte: dict | None = None
        self.alerte_active = False

    # ------------------------------------------------------------------ événements
    def noter(self, maintenant: datetime, type_evenement: str, detail: str) -> None:
        """Ajoute un événement en tête du journal affiché (les plus récents d'abord)."""
        self.journal.appendleft(
            {"horodatage": maintenant.isoformat(), "type": type_evenement, "detail": detail}
        )

    def connexion_ouverte(self, maintenant: datetime) -> None:
        """La connexion WebSocket vient de s'ouvrir."""
        self.statut = "connecte"
        self.noter(maintenant, "connexion", "Connexion au flux ouverte")

    def connexion_perdue(self, maintenant: datetime, motif: str) -> None:
        """La connexion est tombée ou a été fermée : une nouvelle tentative suivra."""
        self.statut = "deconnecte"
        self.compteurs["reconnexions"] += 1
        self.noter(maintenant, "coupure", f"Connexion perdue ({motif}) : nouvelle tentative")

    # ------------------------------------------------------------------ messages du contrat
    def traiter_message(self, texte: str, maintenant: datetime) -> None:
        """Applique un message JSON du flux (snapshot, bars, revision, alert, heartbeat, error)."""
        message = json.loads(texte)
        genre = message.get("type") if isinstance(message, dict) else None
        if genre in ("snapshot", "bars"):
            self._traiter_barres(message.get("bars") or [], genre == "snapshot", maintenant)
        elif genre == "revision":
            self.compteurs["revisions"] += 1
            barre = message.get("bar") or {}
            champs = ", ".join(message.get("changed_fields", []))
            detail = (f"Barre du {barre.get('timestamp')} corrigée ({champs}) : "
                      "non appliquée, réchauffe nécessaire")
            self.noter(maintenant, "revision", detail)
        elif genre == "alert":
            self.compteurs["alertes"] += 1
            self.alerte_active = True
            self.derniere_alerte = {
                "type": message.get("kind"), "message": message.get("message"),
                "barre": message.get("bar_timestamp"), "detectee": message.get("detected_at"),
            }
            self.noter(maintenant, "alerte", f"Alerte {message.get('kind')} : {message.get('message')}")
        elif genre == "heartbeat":
            self.compteurs["battements"] += 1
            self.dernier_battement = message.get("server_time")
        elif genre == "error":
            self.compteurs["erreurs_serveur"] += 1
            self.noter(maintenant, "erreur", f"Erreur du serveur Data : {message.get('detail')}")

    def _traiter_barres(self, barres: list, instantane: bool, maintenant: datetime) -> None:
        nouvelles = []
        for donnee in barres:
            if not isinstance(donnee, dict):
                continue
            cle = (donnee.get("timestamp"), donnee.get("contract_instrument_id"))
            if cle in self._vues:
                self.compteurs["doublons_ignores"] += 1
                continue
            try:
                bougie = vers_bougie(donnee, self.instrument_id, self.horizon)
            except (ValidationError, ValueError, TypeError):
                self.compteurs["hors_contrat"] += 1
                continue
            self._vues.add(cle)
            nouvelles.append((bougie, donnee.get("source", bougie.source)))
        # Le contrat ne garantit pas l'ordre (rattrapage après coupure) : tri avant tout calcul.
        for bougie, source in sorted(nouvelles, key=lambda b: b[0].timestamp):
            if self._etat.dernier_timestamp is not None and bougie.timestamp <= self._etat.dernier_timestamp:
                self.compteurs["en_retard_ignorees"] += 1
                continue
            self._etat, ind = mettre_a_jour(self._etat, bougie)
            self.compteurs["instantane" if instantane else "direct"] += 1
            self.sources[source] = self.sources.get(source, 0) + 1
            self.derniere_barre = {"timestamp": bougie.timestamp.isoformat(), "close": bougie.close,
                                   "volume": bougie.volume, "source": source}
            self.points.append({"timestamp": bougie.timestamp.isoformat(), "close": bougie.close,
                                **ind.model_dump()})
        if nouvelles:
            self.derniere_reception = maintenant
            self.alerte_active = False  # le flux a repris : l'alerte précédente n'est plus d'actualité
        if instantane:
            self.noter(maintenant, "instantane", f"Instantané reçu : {len(nouvelles)} barre(s)")

    # ------------------------------------------------------------------ lecture
    def silence(self, maintenant: datetime) -> bool:
        """Vrai sur alerte du serveur, ou si aucune barre n'est arrivée depuis 15 s alors que connecté."""
        if self.alerte_active:
            return True
        if self.statut != "connecte" or self.derniere_reception is None:
            return False
        return (maintenant - self.derniere_reception).total_seconds() > SILENCE_SECONDES

    def etat(self, maintenant: datetime, nb_points: int = 300) -> dict:
        """Vue sérialisable du moniteur pour l'API (`GET /flux/{id}/etat`)."""
        silence = self.silence(maintenant)
        source = self.derniere_barre["source"] if self.derniere_barre else None
        derniers = list(self.points)[-nb_points:]
        return {
            "instrument_id": self.instrument_id,
            "horizon": self.horizon,
            "statut": "silence" if silence and self.statut == "connecte" else self.statut,
            "adresse": self.adresse_affichee,
            "signaux_suspendus": silence or self.statut != "connecte",
            "source": source,
            "libelle_source": LIBELLE_SOURCE.get(source, "Source inconnue") if source else None,
            "donnees_en_direct": source == "databento_live",
            "sources": dict(self.sources),
            "compteurs": dict(self.compteurs),
            "derniere_barre": self.derniere_barre,
            "secondes_depuis_derniere_reception": (
                round((maintenant - self.derniere_reception).total_seconds(), 1)
                if self.derniere_reception else None
            ),
            "dernier_battement": self.dernier_battement,
            "derniere_alerte": self.derniere_alerte,
            "indicateurs": {k: v for k, v in derniers[-1].items() if k not in ("timestamp", "close")}
            if derniers else None,
            "points": derniers,
            "journal": list(self.journal),
        }


def adresse_du_flux(
    url_base: str, instrument_id: str, horizon: str, snapshot: int, cle: str | None
) -> tuple[str, str]:
    """(adresse de connexion, adresse affichable sans la clé)."""
    affichee = f"{url_base.rstrip('/')}/stream/{instrument_id}?horizon={horizon}&snapshot={snapshot}"
    return (affichee + "&api_key=" + quote(cle) if cle else affichee), affichee


async def ecouter(
    moniteur: MoniteurFlux,
    adresse: str,
    maintenant: Callable[[], datetime] = lambda: datetime.now(UTC),
    reconnecter: bool = True,
) -> None:
    """Boucle d'écoute avec reconnexion progressive ; s'arrête quand la tâche est annulée."""
    delai = 1.0
    while True:
        moniteur.statut = "connexion"
        try:
            async with connect(adresse, max_size=50_000_000) as connexion:
                moniteur.connexion_ouverte(maintenant())
                journaliser_decision("flux_moniteur_connecte", moniteur.instrument_id,
                                     {"adresse": moniteur.adresse_affichee, "horizon": moniteur.horizon})
                delai = 1.0
                async for texte in connexion:
                    try:
                        moniteur.traiter_message(texte, maintenant())
                    except (json.JSONDecodeError, AttributeError):
                        moniteur.noter(maintenant(), "erreur", "Message illisible ignoré")
        except (OSError, WebSocketException) as erreur:
            moniteur.connexion_perdue(maintenant(), type(erreur).__name__)
            journaliser_decision("flux_moniteur_coupure", moniteur.instrument_id,
                                 {"type_erreur": type(erreur).__name__, "compteurs": moniteur.compteurs})
        else:
            moniteur.connexion_perdue(maintenant(), "fermée par le serveur")
        if not reconnecter:
            return
        await asyncio.sleep(delai)
        delai = min(delai * 2, DELAI_RECONNEXION_MAX_SECONDES)


def configuration_flux() -> tuple[str, str | None]:
    """URL de base du flux Data et clé d'accès éventuelle, lues dans l'environnement."""
    return os.getenv(VARIABLE_ENV_URL_FLUX, URL_FLUX_DEFAUT), os.getenv(VARIABLE_ENV_CLE) or None
