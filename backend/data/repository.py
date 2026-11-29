"""Accès aux données réelles via l'API HTTP de la Piste Data (mode production)."""

import os

import httpx

from audit.logger import journaliser_decision
from contracts.schemas import Bougie

# Horizons servis par la Piste DATA (réponse DA2) et timeframe correspondant du contrat Bougie.
HORIZON_PAR_DEFAUT = "1d"
TIMEFRAME_PAR_HORIZON = {"1d": "1D", "1h": "1h", "1m": "1m", "1s": "1s"}
# API Data 2.4.0 : au plus 5 000 bougies par appel (500 par défaut) ; au-delà, pagination par `start`.
LIMITE_SERIES = 5000
DEBUT_HISTORIQUE = "1970-01-01T00:00:00Z"


class DataRepository:
    """Accès aux données de la Piste DATA.

    La Piste Quant ne contacte pas directement Databento.
    Elle consomme uniquement l'API exposée par la Piste DATA.
    """

    def __init__(self, base_url: str | None = None):
        """Initialise le repository avec l'URL de la Piste DATA.

        Priorité :
        1. base_url fourni explicitement ;
        2. variable d'environnement PISTE_DATA_API_URL ;
        3. valeur par défaut http://localhost:8001.
        """
        self.base_url = (
            base_url
            or os.getenv(
                "PISTE_DATA_API_URL",
                "http://localhost:8001",
            )
        ).rstrip("/")

    def health(self) -> dict:
        """Vérifie que la Piste DATA est disponible."""
        response = httpx.get(
            f"{self.base_url}/health",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    def quality(self, instrument_id: str) -> dict:
        """Récupère le rapport de qualité des données."""
        response = httpx.get(
            f"{self.base_url}/api/v1/instruments/{instrument_id}/quality",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    def gaps(self, instrument_id: str) -> dict:
        """Récupère les informations sur les gaps."""
        response = httpx.get(
            f"{self.base_url}/api/v1/instruments/{instrument_id}/gaps",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    def candles(self, instrument_id: str) -> list[Bougie]:
        """Récupère les bougies validées depuis la Piste DATA.

        Séquence obligatoire :
        health -> quality -> gaps -> candles
        """
        # 1. Vérification de disponibilité de la Piste DATA
        self.health()

        # 2. Vérification de la qualité des données
        quality = self.quality(instrument_id)

        if quality.get("valid") is False:
            raise ValueError(
                f"Données DATA invalides pour {instrument_id} : "
                f"{quality.get('errors', [])}"
            )

        # 3. Vérification des gaps
        self.gaps(instrument_id)

        # 4. Récupération des bougies
        response = httpx.get(
            f"{self.base_url}/api/v1/instruments/"
            f"{instrument_id}/candles",
            timeout=10.0,
        )
        response.raise_for_status()

        donnees = response.json()

        bougies = []

        for donnee in donnees:
            # Le pack DATA actuel est Daily.
            # Le contrat Bougie Quant exige un timeframe.
            donnee.setdefault("timeframe", "1D")

            bougies.append(Bougie(**donnee))

        # 5. Tri chronologique
        return sorted(
            bougies,
            key=lambda bougie: bougie.timestamp,
        )

    def series(self, instrument_id: str, horizon: str = HORIZON_PAR_DEFAUT) -> list[Bougie]:
        """Tout l'historique de la base de la Piste DATA : `GET /marche/{id}/series?horizon=&start=&limit=`.

        Format confirmé par l'API Data 2.4.0 (réponse du 2026-10-26) : objet `{"bars": [...]}`, bougies
        clôturées seulement, au contrat `Bougie` (les champs en plus, comme `run_id`, sont ignorés).
        Sans période, l'API ne rend que les `limit` bougies les plus récentes : la lecture part donc du
        début de l'historique et avance page par page tant qu'une page est pleine.
        """
        if horizon not in TIMEFRAME_PAR_HORIZON:
            raise ValueError(f"Horizon inconnu : {horizon!r} (attendu : {sorted(TIMEFRAME_PAR_HORIZON)}).")
        self.health()
        bougies: list[Bougie] = []
        debut = DEBUT_HISTORIQUE
        while True:
            response = httpx.get(
                f"{self.base_url}/marche/{instrument_id}/series",
                params={"horizon": horizon, "start": debut, "limit": LIMITE_SERIES},
                timeout=30.0,
            )
            response.raise_for_status()
            page = [
                vers_bougie(donnee, instrument_id, horizon)
                for donnee in barres_de_la_reponse(response.json())
            ]
            # `start` est inclusif : la dernière bougie déjà lue revient en tête de la page suivante.
            dernier = bougies[-1].timestamp if bougies else None
            bougies += [b for b in page if dernier is None or b.timestamp > dernier]
            if len(page) < LIMITE_SERIES or not bougies or bougies[-1].timestamp == dernier:
                break
            debut = bougies[-1].timestamp.isoformat()
        return controler_serie(bougies, instrument_id)

    def candles_validees(self, instrument_id: str) -> list[Bougie]:
        """Point d'entrée utilisé par D2/D3/D4 en mode `prod`.

        Depuis le 2026-10-23 : route `/marche/{id}/series?horizon=1d` (`series`). Les anciennes routes
        `/api/v1/instruments/...` (`candles`) lisent un fichier figé au 13/09/2026 et ne connaissent que ES ;
        la Piste DATA déconseille de les utiliser. `candles` reste disponible, mais n'est plus appelée.
        """
        return self.series(instrument_id)


def barres_de_la_reponse(contenu) -> list[dict]:
    """Bougies d'une réponse `/series` : `{"bars": [...]}` (API 2.4.0) ; une liste nue reste acceptée."""
    if isinstance(contenu, dict) and isinstance(contenu.get("bars"), list):
        return contenu["bars"]
    if isinstance(contenu, list):
        return contenu
    raise ValueError(
        f"Réponse de /series inattendue : objet {{\"bars\": [...]}} attendu, reçu {type(contenu).__name__}."
    )


def vers_bougie(donnee: dict, instrument_id: str, horizon: str) -> Bougie:
    """Convertit une bougie reçue de la Piste DATA en `Bougie` validée (refus explicite sinon)."""
    donnee = {"instrument_id": instrument_id, **donnee}
    # L'API 2.4.0 écrit le timeframe comme l'horizon (« 1d ») ; le moteur et le pack écrivent « 1D ».
    attendu = TIMEFRAME_PAR_HORIZON[horizon]
    if donnee.get("timeframe") not in (None, horizon, attendu):
        raise ValueError(f"Bougie de timeframe {donnee['timeframe']!r} reçue pour l'horizon {horizon!r}.")
    donnee["timeframe"] = attendu
    bougie = Bougie.model_validate(donnee)
    if bougie.instrument_id != instrument_id:
        raise ValueError(f"Bougie de {bougie.instrument_id} reçue pour {instrument_id}.")
    return bougie


def controler_serie(bougies: list[Bougie], instrument_id: str) -> list[Bougie]:
    """Trie par horodatage et refuse les doublons : D2 n'accepte qu'un flux strictement chronologique (D-026).

    Trace le chargement dans le journal d'audit (nombre de bougies et période), sans bloquer sur les trous.
    """
    triees = sorted(bougies, key=lambda bougie: bougie.timestamp)
    doublons = [b.timestamp for b, s in zip(triees, triees[1:], strict=False) if b.timestamp == s.timestamp]
    if doublons:
        raise ValueError(
            f"{len(doublons)} horodatage(s) en double dans la série {instrument_id} reçue de la Piste DATA "
            f"(premier : {doublons[0].isoformat()})."
        )
    periode = f"{triees[0].timestamp.isoformat()} -> {triees[-1].timestamp.isoformat()}" if triees else None
    journaliser_decision(
        "chargement_series_data", instrument_id, {"nb_bougies": len(triees), "periode": periode}
    )
    return triees
