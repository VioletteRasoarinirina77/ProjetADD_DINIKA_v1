"""Service FastAPI — Piste Quant (D2/D3/D4).

Expose calculer_signal_quantitatif() (D2+D4) et walk_forward_backtest() (D3)
via une API HTTP, pour que la Piste IA (D6) et le tableau de bord (D7)
puissent les consommer sans dépendre du langage/environnement de qui les appelle.

MISE À JOUR :
- Calcul incrémental réellement branché.
- L'accès à l'API de la Piste DATA est centralisé dans DataRepository.
- main.py ne contacte plus directement l'API DATA.
- En production, les données passent par DataRepository :
  health -> quality -> gaps -> candles.

Source des Bougies (voir obtenir_bougies()) :
- ENVIRONMENT=prod : API de la Piste DATA via DataRepository (tous instruments).
- Tout autre environnement (dev, pack, ou absent) :
  - instrument REEL_GELE (ES) : exclusivement le pack gelé DINIKA_ES_QUANT_PACK,
    vérifié par SHA-256 -- jamais de fixture pour un instrument qui dispose de
    données réelles, quel que soit l'environnement.
  - instrument SYNTHETIQUE (GOLD, aucun pack réel n'existe) : fixtures locales,
    toujours présentées comme synthétiques.
"""

import asyncio
import json
import math
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError

from audit.logger import execution, id_execution_courant, journaliser_decision, journaliser_requete
from backtest.walk_forward import walk_forward_backtest, walk_forward_backtest_detaille
from config.instruments import (
    INSTRUMENTS,
    TAILLE_TEST_DEFAUT,
    TAILLE_TRAIN_DEFAUT,
    VARIABLE_ENV_SYNTHETIQUE,
    OrigineDonnees,
    instruments_avec_donnees_reelles,
    obtenir_config,
    resoudre_capital_portefeuille,
    synthetique_autorise,
)
from contracts.schemas import (
    VERSION_CONTRAT_SIGNAL,
    Bougie,
    IndicateursHorodates,
    IndicateursTechniques,
    PositionRisque,
    SignalFusionne,
    SignalQuantitatif,
    ValidationBacktest,
)
from dashboard.alertes import Alerte, generer_alertes
from dashboard.synthese import (
    BANDEAU_AVERTISSEMENT,
    FENETRE_MAX_BOUGIES_PACK,
    construire_synthese_panneau_risque,
    libelle_origine_donnees,
)
from data.moniteur_flux import MoniteurFlux, adresse_du_flux, configuration_flux, ecouter
from data.repository import DataRepository
from indicators.conventions import observations_requises
from indicators.incremental import EtatIndicateurs, mettre_a_jour
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import ErreurIntegritePack, PackDataRepository
from integration.reconciliation import AnomalieReconciliation, comparer_sources
from integration.source_pack import (  # noqa: F401  (PACK_DIR_DEFAUT réexporté)
    PACK_DIR_DEFAUT,
    creer_repository_pack,
)
from ml.evaluation import CHAMPS_BASE, evaluer_filtres
from paper_trading.live import Decision, Evenement, PerformanceSimulation, SimulationEnDirect
from paper_trading.portfolio import (
    PLAFOND_EXPOSITION_RATIO_DEFAUT,
    ResultatPortefeuille,
    simuler_portefeuille,
)
from paper_trading.signal_fusionne import lire_signal_fusionne
from paper_trading.simulator import (
    TAILLE_HORS_ECHANTILLON_DEFAUT,
    ResultatPaperTrading,
    simuler_paper_trading_hors_echantillon,
)
from risk.niveau_risque import evaluer_niveau_risque
from risk.position_sizing import calculer_risque
from stockage.depot import VARIABLE_ENV_BASE, DepotQuant
from strategy.rules import croisement_haussier

load_dotenv()

app = FastAPI(
    title="DINIKA — Piste Quant",
    description=(
        "Indicateurs techniques (D2), backtesting walk-forward (D3), gestion du risque (D4), "
        "tableau de bord (D7) et paper-trading (D8). Aucun ordre réel."
    ),
    version="1.0.0",
)

# Interface React (frontend/, D-044) : servie par Vite sur un autre port, elle doit pouvoir appeler l'API.
# Origines autorisées : DINIKA_CORS_ORIGINES (séparées par des virgules), par défaut le serveur Vite local.
VARIABLE_ENV_CORS = "DINIKA_CORS_ORIGINES"
ORIGINES_CORS_DEFAUT = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
ORIGINES_CORS = [o.strip() for o in os.getenv(VARIABLE_ENV_CORS, ORIGINES_CORS_DEFAUT).split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINES_CORS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Id-Execution"],
    expose_headers=["X-Id-Execution"],
)

EN_TETE_ID_EXECUTION = "X-Id-Execution"  # identifiant de corrélation d'une requête (A9)


@app.middleware("http")
async def middleware_journal_audit(request: Request, call_next):
    """Trace chaque requête reçue par le service.

    Journalise :
    - méthode HTTP ;
    - chemin ;
    - code de statut ;
    - durée d'exécution.

    Répond à l'exigence de journal d'audit du projet.

    Chaque requête est une exécution (A9) : la ligne de la requête et celles des décisions qu'elle
    produit partagent un `id_execution`, renvoyé dans l'en-tête `X-Id-Execution`. Un appelant
    (D6, D7) peut fournir le sien dans ce même en-tête pour relier ses propres journaux.

    Une exception interne non gérée est journalisée (statut 500, nom de sa classe seulement, sans message,
    trace, paramètres ni contenu de la requête), puis propagée telle quelle : le serveur produit la
    réponse 500 comme avant, en dehors de ce middleware, donc sans en-tête `X-Id-Execution`.
    """
    debut = time.perf_counter()

    with execution(request.headers.get(EN_TETE_ID_EXECUTION)) as id_execution:
        try:
            reponse = await call_next(request)
        except Exception as erreur:
            journaliser_requete(
                request.method,
                request.url.path,
                500,
                (time.perf_counter() - debut) * 1000,
                type_erreur=type(erreur).__name__,
            )
            raise

        duree_ms = (time.perf_counter() - debut) * 1000

        journaliser_requete(
            request.method,
            request.url.path,
            reponse.status_code,
            duree_ms,
        )

    reponse.headers[EN_TETE_ID_EXECUTION] = id_execution
    return reponse


FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Fixtures SYNTHÉTIQUES, servies uniquement si DINIKA_AUTORISER_SYNTHETIQUE l'autorise (D-025). ES n'y figure
# pas : un instrument adossé à un pack réel n'est jamais servi depuis une fixture.
FIXTURES_PAR_INSTRUMENT = {
    "GOLD": "backtest/bougies_gold_150h.json",
}


# ---------------------------------------------------------------------------
# ACCÈS AUX DONNÉES
# ---------------------------------------------------------------------------

def obtenir_bougies_depuis_fixtures(instrument_id: str) -> list[Bougie]:
    """Source de secours pour le développement local.

    Les fixtures permettent de travailler sans dépendre de la disponibilité
    de l'API de la Piste DATA.
    """
    nom_fichier = FIXTURES_PAR_INSTRUMENT.get(instrument_id)

    if nom_fichier is None:
        raise HTTPException(
            status_code=404,
            detail=f"Pas de fixture pour {instrument_id}.",
        )

    chemin_fichier = FIXTURES_DIR / nom_fichier

    try:
        with open(chemin_fichier, encoding="utf-8") as fichier:
            donnees = json.load(fichier)
    except FileNotFoundError as erreur:
        raise HTTPException(
            status_code=404,
            detail=f"Fixture introuvable pour {instrument_id}.",
        ) from erreur
    except json.JSONDecodeError as erreur:
        raise HTTPException(
            status_code=500,
            detail=f"Fixture invalide pour {instrument_id}.",
        ) from erreur

    return [Bougie(**donnee) for donnee in donnees]


# Instance unique du repository.
# Le repository centralise désormais tous les appels vers la Piste DATA.
def _creer_repository_data() -> DataRepository:
    """Crée le repository DATA avec la configuration courante."""
    return DataRepository()


def obtenir_bougies_via_api(instrument_id: str) -> list[Bougie]:
    """Récupère les données validées depuis la Piste DATA."""
    repository_data = _creer_repository_data()

    try:
        return repository_data.candles_validees(instrument_id)

    except ValueError as erreur:
        raise HTTPException(
            status_code=502,
            detail=str(erreur),
        ) from erreur

    except Exception as erreur:
        raise HTTPException(
            status_code=503,
            detail=(
                f"API de la Piste DATA indisponible pour "
                f"{instrument_id} : {erreur}"
            ),
        ) from erreur







def _creer_repository_pack() -> PackDataRepository:
    """Repository sur le pack gelé livré par la Piste Data (SHA-256 vérifié).

    Délègue à la source unique (`integration/source_pack.py`) : dossier configurable par
    DINIKA_PACK_DIR, sinon le pack versionné du dépôt.
    """
    return creer_repository_pack()


def _instrument_est_reel(instrument_id: str) -> bool:
    return obtenir_config(instrument_id).origine_donnees is OrigineDonnees.REEL_GELE


def obtenir_bougies(instrument_id: str) -> list[Bougie]:
    """Point d'entrée unique pour récupérer les bougies.

    - prod : DataRepository -> API Piste DATA (la seule source "live") ;
    - tout autre environnement (dev, pack, ou absent), pour un instrument
      REEL_GELE (ES) : le pack gelé DINIKA_ES_QUANT_PACK est la SEULE source
      de données marché, vérifiée par SHA-256 -- jamais de fixture pour un
      instrument qui dispose de données réelles. Aucune valeur de marché
      inventée ou externe n'entre dans D2/D3/D4 pour cet instrument ;
    - instrument SYNTHETIQUE (GOLD) : aucun pack réel n'existe -> fixtures,
      toujours présentées comme synthétiques (voir /provenance), jamais
      confondues avec une donnée réelle.
    """
    environnement = os.getenv("ENVIRONMENT", "dev").lower()

    if environnement == "prod":
        return obtenir_bougies_via_api(instrument_id)

    if instrument_id in INSTRUMENTS and _instrument_est_reel(instrument_id):
        try:
            return _creer_repository_pack().candles_validees(instrument_id)
        except (ErreurIntegritePack, ValueError, FileNotFoundError) as erreur:
            raise HTTPException(
                status_code=503,
                detail=f"Pack de données inutilisable pour {instrument_id} : {erreur}",
            ) from erreur

    # D-025 : une fixture synthétique n'est servie que sur autorisation explicite, pour qu'un déploiement
    # ne puisse pas produire par mégarde des signaux sur des données inventées.
    if instrument_id in INSTRUMENTS and not synthetique_autorise():
        raise HTTPException(
            status_code=403,
            detail=(
                f"{instrument_id} ne dispose que de données SYNTHÉTIQUES (fixtures de démonstration). "
                f"Définir {VARIABLE_ENV_SYNTHETIQUE}=1 pour les autoriser explicitement."
            ),
        )

    return obtenir_bougies_depuis_fixtures(instrument_id)


def _provenance_donnees(instrument_id: str) -> dict:
    """Origine des données RÉELLEMENT utilisées pour un résultat (traçabilité).

    Doit toujours rester le miroir exact de obtenir_bougies() : annoncer une
    origine qui ne correspond pas aux données effectivement chargées induirait
    le journal d'audit et les consommateurs de /provenance en erreur.

    - prod : API de la Piste Data -> origine de la config, sans hash (le service DATA n'en fournit pas) ;
    - tout autre environnement (dev, pack, ou absent), instrument REEL_GELE (ES) :
      obtenir_bougies() lit exclusivement le pack gelé -> origine de la config
      (réel gelé) + version + hash du pack ;
    - instrument SYNTHETIQUE (GOLD) : fixtures -> toujours synthétique, sans hash.
    """
    environnement = os.getenv("ENVIRONMENT", "dev").lower()
    if environnement != "prod" and _instrument_est_reel(instrument_id):
        origine = obtenir_config(instrument_id).origine_donnees.value
        return {"origine_donnees": origine, **_creer_repository_pack().provenance()}
    if environnement == "prod":
        origine = obtenir_config(instrument_id).origine_donnees.value
    else:
        origine = OrigineDonnees.SYNTHETIQUE.value
    return {"origine_donnees": origine, "dataset_version": None, "sha256": None}


# ---------------------------------------------------------------------------
# ÉTAT INCRÉMENTAL
# ---------------------------------------------------------------------------

_etats_indicateurs: dict[str, EtatIndicateurs] = {}
_dernier_signal: dict[str, SignalQuantitatif] = {}
# Unité de temps des bougies qui ont chauffé l'état (D-051) : une bougie d'une autre unité est refusée.
_timeframes_etat: dict[str, str] = {}

# ---------------------------------------------------------------------------
# STOCKAGE POSTGRESQL (D-042) : facultatif, activé par DINIKA_DATABASE_URL
# ---------------------------------------------------------------------------

_depot: DepotQuant | None = None
_url_depot: str | None = None
_echec_ouverture_base: tuple[str, float] | None = None  # URL et instant du dernier échec de connexion
DELAI_NOUVEL_ESSAI_BASE_SECONDES = 30.0
BASE_INJOIGNABLE = "Base PostgreSQL injoignable : est-elle démarrée ?"


def _obtenir_depot() -> DepotQuant | None:
    """Dépôt de la base configurée, ou None si la base est désactivée ou injoignable (fichiers seulement).

    Une base arrêtée ne fait jamais échouer un calcul : l'échec est tracé, et une nouvelle connexion n'est
    tentée qu'après un délai, pour ne pas ralentir chaque requête.
    """
    global _depot, _url_depot, _echec_ouverture_base
    url = os.getenv(VARIABLE_ENV_BASE)
    if not url:
        return None
    if _depot is not None and url == _url_depot:
        return _depot
    if _echec_ouverture_base is not None:
        url_echec, instant = _echec_ouverture_base
        if url_echec == url and time.monotonic() - instant < DELAI_NOUVEL_ESSAI_BASE_SECONDES:
            return None
    try:
        depot = DepotQuant(url)
    except (SQLAlchemyError, OSError) as erreur:
        _echec_ouverture_base = (url, time.monotonic())
        journaliser_decision(
            "stockage_erreur", "base", {"operation": "ouverture", "type_erreur": type(erreur).__name__}
        )
        return None
    _depot, _url_depot, _echec_ouverture_base = depot, url, None
    return _depot


def _etat_stockage() -> str:
    """« desactive » (aucune URL), « ok » ou « injoignable »."""
    if not os.getenv(VARIABLE_ENV_BASE):
        return "desactive"
    depot = _obtenir_depot()
    return "ok" if depot is not None and depot.verifier() else "injoignable"


def _stocker_signal(signal: SignalQuantitatif) -> None:
    depot = _obtenir_depot()
    if depot is not None:
        depot.enregistrer_signal(signal, id_execution_courant())


def _depot_ou_503() -> DepotQuant:
    depot = _obtenir_depot()
    if depot is None:
        if os.getenv(VARIABLE_ENV_BASE):
            raise HTTPException(status_code=503, detail=BASE_INJOIGNABLE)
        raise HTTPException(
            status_code=503,
            detail=f"Stockage PostgreSQL non configuré : définir {VARIABLE_ENV_BASE} (docker-compose.yml).",
        )
    return depot


def _lire_base(lecture):
    """Exécute `lecture(depot)` ; une panne de la base pendant la lecture donne un 503, jamais un 500."""
    try:
        return lecture(_depot_ou_503())
    except SQLAlchemyError as erreur:
        raise HTTPException(status_code=503, detail=BASE_INJOIGNABLE) from erreur


def _etat_ou_chauffer(instrument_id: str) -> EtatIndicateurs:
    """Renvoie l'état incrémental de l'instrument.

    Lors du premier appel :
    - récupération de l'historique ;
    - tri chronologique ;
    - chauffage de l'état incrémental.

    Les appels suivants réutilisent l'état conservé en mémoire.
    """
    if instrument_id not in _etats_indicateurs:
        bougies_historiques = sorted(
            obtenir_bougies(instrument_id),
            key=lambda b: b.timestamp,
        )

        if not bougies_historiques:
            raise ValueError(
                f"Aucune bougie disponible pour {instrument_id}."
            )

        etat = EtatIndicateurs()
        etat_precedent = etat
        indicateurs = None

        for bougie in bougies_historiques:
            etat_precedent = etat
            etat, indicateurs = mettre_a_jour(
                etat,
                bougie,
            )

        if indicateurs is None:
            raise ValueError(
                f"Impossible de calculer les indicateurs pour {instrument_id}."
            )

        _etats_indicateurs[instrument_id] = etat
        _timeframes_etat[instrument_id] = bougies_historiques[-1].timeframe

        validation = _validation_historique(instrument_id, bougies_historiques)
        _dernier_signal[instrument_id] = _construire_signal(
            bougies_historiques[-1],
            indicateurs,
            etat_precedent,
            etat,
            validation,
            # v1.2.0 (IA4) : date du calcul du taux, conservée tant que le taux est réutilisé.
            datetime.now(UTC) if validation is not None else None,
        )
        _stocker_signal(_dernier_signal[instrument_id])

    return _etats_indicateurs[instrument_id]


def _validation_historique(instrument_id: str, bougies: list[Bougie]) -> ValidationBacktest | None:
    """Walk-forward D3 de référence (protocole dans config, D-030) dont vient `taux_reussite_historique`.

    Calculé une fois à la chauffe, puis réutilisé à chaque nouvelle bougie : sur un long historique, une
    bougie de plus ne change pas sensiblement le taux, et la mise à jour reste à coût constant (D2 < 5 s).
    Historique trop court pour une fenêtre : None, aucun taux n'est publié (jamais inventé).
    """
    parametres = obtenir_config(instrument_id).signal
    try:
        return walk_forward_backtest(
            bougies,
            instrument_id,
            parametres.taille_train_validation,
            parametres.taille_test_validation,
        )
    except ValueError:
        return None


def _construire_signal(
    bougie: Bougie,
    indicateurs: IndicateursTechniques,
    etat_avant: EtatIndicateurs,
    etat_apres: EtatIndicateurs,
    validation: ValidationBacktest | None,
    date_calcul_taux_reussite: datetime | None = None,
) -> SignalQuantitatif:
    """Assemble le contrat « Signal quantitatif » v1.2 de `bougie` (D2 + D3 + D4, D-030, D-041)."""
    config = obtenir_config(bougie.instrument_id)
    evaluation = (
        evaluer_niveau_risque(etat_apres.derniers_atr_pourcentage, config.signal)
        if indicateurs.atr_14 is not None
        else None
    )
    return SignalQuantitatif(
        instrument_id=bougie.instrument_id,
        source=bougie.source,
        timeframe=bougie.timeframe,
        timestamp=bougie.timestamp,
        indicateurs=indicateurs,
        risque=calculer_risque(bougie.close, indicateurs.atr_14, bougie.instrument_id),
        validation=validation,
        signal_entree=(
            croisement_haussier(etat_avant.au_dessus_sma, etat_apres.au_dessus_sma)
            if indicateurs.sma_20 is not None
            else None
        ),
        taux_reussite_historique=validation.taux_reussite if validation is not None else None,
        niveau_risque=evaluation.niveau if evaluation is not None else None,
        evaluation_risque=evaluation,
        date_calcul_taux_reussite=date_calcul_taux_reussite,
    )


# ---------------------------------------------------------------------------
# HEALTH
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    """Sonde de disponibilité : instruments configurés et état du stockage, sans dépendre des données."""
    return {
        "statut": "ok",
        "version": app.version,
        "stockage": _etat_stockage(),
        "instruments_configures": list(INSTRUMENTS.keys()),
    }


@app.get("/instruments")
def lister_instruments() -> list[dict]:
    """Instruments configurés et leurs paramètres de contrat et de risque, lus dans `config/instruments.py`.

    `disponible` : données réelles gelées, ou fixtures synthétiques autorisées (D-025). Le protocole de
    référence est celui du taux de réussite publié dans le Signal (250/60 pour ES).
    """
    resultat = []
    for instrument_id, config in INSTRUMENTS.items():
        reel = config.origine_donnees is OrigineDonnees.REEL_GELE
        resultat.append({
            "instrument_id": instrument_id,
            "libelle": config.libelle,
            "origine_donnees": config.origine_donnees.value,
            "disponible": reel or synthetique_autorise(),
            "devise": config.devise,
            "timeframe": config.timeframe_defaut,
            "multiplicateur_contrat": config.multiplicateur_contrat,
            "taille_tick": config.taille_tick,
            "commission_par_contrat_dollars": config.commission_par_contrat_dollars,
            "capital_virtuel_defaut": config.capital_virtuel_defaut,
            "pourcentage_risque_par_trade": config.risque.pourcentage_risque_par_trade,
            "multiplicateur_atr_stop": config.risque.multiplicateur_atr_stop,
            "ratio_risque_gain": config.risque.ratio_risque_gain,
            "taille_train_reference": config.signal.taille_train_validation,
            "taille_test_reference": config.signal.taille_test_validation,
        })
    return resultat


# ---------------------------------------------------------------------------
# D2 + D4 : SIGNAL QUANTITATIF
# ---------------------------------------------------------------------------

@app.get(
    "/signal/{instrument_id}",
    response_model=SignalQuantitatif,
)
def obtenir_signal(instrument_id: str) -> SignalQuantitatif:
    """Retourne le dernier signal quantitatif.

    Utilisé notamment par :
    - Piste IA D6 ;
    - tableau de bord D7.

    Après le premier chauffage, le calcul incrémental est réutilisé.
    """
    if instrument_id not in INSTRUMENTS:
        raise HTTPException(
            status_code=404,
            detail=f"Instrument inconnu : {instrument_id}",
        )

    try:
        _etat_ou_chauffer(instrument_id)

    except HTTPException:
        raise

    except (ValueError, KeyError) as erreur:
        raise HTTPException(
            status_code=422,
            detail=str(erreur),
        ) from erreur

    signal = _dernier_signal[instrument_id]

    journaliser_decision(
        "signal_quantitatif",
        instrument_id,
        {
            "rsi_14": signal.indicateurs.rsi_14,
            "atr_14": signal.indicateurs.atr_14,
            "stop_loss": signal.risque.stop_loss,
            "take_profit": signal.risque.take_profit,
            "taille_position_recommandee": (
                signal.risque.taille_position_recommandee
            ),
            "version_contrat": signal.version_contrat,
            "signal_entree": signal.signal_entree,
            "taux_reussite_historique": signal.taux_reussite_historique,
            "niveau_risque": signal.niveau_risque,
        },
    )

    return signal


# ---------------------------------------------------------------------------
# NOUVELLE BOUGIE : CALCUL INCRÉMENTAL
# ---------------------------------------------------------------------------

@app.post(
    "/bougie/{instrument_id}",
    response_model=SignalQuantitatif,
)
def ingerer_bougie(
    instrument_id: str,
    nouvelle_bougie: Bougie,
) -> SignalQuantitatif:
    """Injecte une nouvelle bougie et met à jour les indicateurs.

    Le calcul utilise uniquement l'état incrémental déjà présent en mémoire.
    L'historique n'est donc pas retraité après le chauffage initial.
    """
    if instrument_id not in INSTRUMENTS:
        raise HTTPException(
            status_code=404,
            detail=f"Instrument inconnu : {instrument_id}",
        )

    if nouvelle_bougie.instrument_id != instrument_id:
        raise HTTPException(
            status_code=422,
            detail=(
                f"instrument_id du chemin ({instrument_id}) et du corps "
                f"({nouvelle_bougie.instrument_id}) ne correspondent pas."
            ),
        )

    try:
        etat_actuel = _etat_ou_chauffer(instrument_id)

        # D-051 : une barre d'une seconde (flux temps réel Data) ne doit jamais entrer dans l'état journalier
        # du signal ni déclencher une exécution D8. Elle relève du moniteur de flux (/flux/{id}).
        attendu = _timeframes_etat.get(instrument_id)
        if attendu is not None and nouvelle_bougie.timeframe != attendu:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Bougie de timeframe {nouvelle_bougie.timeframe} refusée : l'état des indicateurs de "
                    f"{instrument_id} est en {attendu}. Les barres du flux temps réel vont au moniteur /flux."
                ),
            )

        nouvel_etat, indicateurs = mettre_a_jour(
            etat_actuel,
            nouvelle_bougie,
        )

        signal = _construire_signal(
            nouvelle_bougie,
            indicateurs,
            etat_actuel,
            nouvel_etat,
            _dernier_signal[instrument_id].validation,
            _dernier_signal[instrument_id].date_calcul_taux_reussite,
        )
        _etats_indicateurs[instrument_id] = nouvel_etat

    except HTTPException:
        raise

    except (ValueError, KeyError) as erreur:
        raise HTTPException(
            status_code=422,
            detail=str(erreur),
        ) from erreur

    _dernier_signal[instrument_id] = signal
    _stocker_signal(signal)

    # D8 : un ordre en attente est exécuté à l'Open de cette bougie, et les positions sont testées contre
    # leurs stop et take-profit (mêmes règles que D3). Sans ordre ni position, rien ne se passe.
    for evenement in _obtenir_simulation().traiter_bougie(nouvelle_bougie):
        journaliser_decision(f"simulation_{evenement.type}", instrument_id, evenement.details)

    journaliser_decision(
        "bougie_ingeree",
        instrument_id,
        {
            "timestamp_bougie": nouvelle_bougie.timestamp,
            "close": nouvelle_bougie.close,
            "rsi_14": signal.indicateurs.rsi_14,
            "atr_14": signal.indicateurs.atr_14,
            "signal_entree": signal.signal_entree,
            "niveau_risque": signal.niveau_risque,
        },
    )

    return signal


# ---------------------------------------------------------------------------
# D8 : PAPER-TRADING EN DIRECT (offre technique §2.7)
# ---------------------------------------------------------------------------

VARIABLE_ENV_JOURNAL_SIMULATION = "DINIKA_JOURNAL_SIMULATION"
JOURNAL_SIMULATION_DEFAUT = Path(__file__).parent / "logs" / "simulation_d8.jsonl"
_simulation: SimulationEnDirect | None = None


def _obtenir_simulation() -> SimulationEnDirect:
    """Simulation unique du service, reconstruite depuis son journal persistant au premier appel."""
    global _simulation
    if _simulation is None:
        _simulation = SimulationEnDirect(
            resoudre_capital_portefeuille(list(INSTRUMENTS)),
            os.getenv(VARIABLE_ENV_JOURNAL_SIMULATION, str(JOURNAL_SIMULATION_DEFAUT)),
            observateur=_copier_journal_en_base,
        )
        _copier_journal_en_base()
    return _simulation


def _copier_journal_en_base(_evenement: Evenement | None = None) -> None:
    """Copie en base ce qui manque du journal D8, y compris ce qui a été écrit pendant une panne (D-042)."""
    depot = _obtenir_depot()
    if depot is not None:
        depot.synchroniser_evenements(_simulation.evenements)


@app.post("/simulation/decision", response_model=Evenement)
def enregistrer_decision_simulation(decision: Decision) -> Evenement:
    """Reçoit une décision (« entrer » ou « attendre ») et la trace dans le journal D8.

    Une décision « entrer » recevable devient un ordre simulé, exécuté à l'Open de la bougie qui suit
    le dernier signal connu, avec l'ATR de ce signal. Source « quant » (signal quantitatif seul, mode
    dégradé si la piste IA est indisponible) ou « fusion » (signal fusionné de D6). Aucun ordre réel.
    """
    _verifier_instrument(decision.instrument_id)
    _etat_ou_chauffer(decision.instrument_id)
    signal = _dernier_signal[decision.instrument_id]
    evenement = _obtenir_simulation().enregistrer_decision(
        decision, signal.indicateurs.atr_14, signal.timestamp
    )
    journaliser_decision("simulation_decision", decision.instrument_id, evenement.details)
    return evenement


@app.get("/simulation/signal-fusionne/{instrument_id}", response_model=SignalFusionne)
def obtenir_signal_fusionne(instrument_id: str) -> SignalFusionne:
    """Décision courante : Signal fusionné de la Piste IA, ou « technique seule » si elle est absente."""
    _verifier_instrument(instrument_id)
    _etat_ou_chauffer(instrument_id)
    return lire_signal_fusionne(_dernier_signal[instrument_id])


@app.post("/simulation/decision-fusionnee/{instrument_id}", response_model=Evenement)
def appliquer_signal_fusionne(instrument_id: str) -> Evenement:
    """Trace dans le journal D8 la décision du Signal fusionné courant (D-048).

    Source « fusion » en mode complet ; source « quant » en mode technique seule, ce qui marque la décision
    « IA indisponible » (IA10). Taille et stops restent calculés par D4 à l'exécution.
    """
    fusion = obtenir_signal_fusionne(instrument_id)
    return enregistrer_decision_simulation(
        Decision(
            instrument_id=instrument_id,
            decision=fusion.decision,
            source="fusion" if fusion.mode_fusion == "complet" else "quant",
            justification=fusion.explication,
            signal_id=str(fusion.signal_id),
            mode_fusion=fusion.mode_fusion,
            conviction=fusion.conviction,
        )
    )


class CampagneHorsEchantillon(ResultatPaperTrading):
    """Campagne D8 rejouée sur la zone hors-échantillon d'un instrument, jamais vue par D3."""

    taille_hors_echantillon: int
    nb_trades: int
    taux_reussite: float | None
    rendement: float
    drawdown_max: float
    provenance: dict
    avertissement: str


_campagnes: dict[tuple[str, str | None, int], CampagneHorsEchantillon] = {}


def _drawdown_max(courbe: list[float]) -> float:
    sommet, pire = courbe[0], 0.0
    for capital in courbe:
        sommet = max(sommet, capital)
        pire = max(pire, (sommet - capital) / sommet)
    return pire


@app.get("/simulation/hors-echantillon/{instrument_id}", response_model=CampagneHorsEchantillon)
def campagne_hors_echantillon(
    instrument_id: str,
    taille: int = Query(
        TAILLE_HORS_ECHANTILLON_DEFAUT, ge=20, le=2000, description="Bougies les plus récentes"
    ),
) -> CampagneHorsEchantillon:
    """Rejoue D8 sur les bougies les plus récentes, calibrées sur la seule zone de validation.

    Le pack est gelé : aucune nouvelle bougie n'arrive, et cette campagne est donc la preuve
    hors-échantillon disponible sur données réelles. Résultat mis en cache par données, et enregistré en
    base si elle est active.
    """
    _verifier_instrument(instrument_id)
    provenance = _provenance_donnees(instrument_id)
    cle = (instrument_id, provenance.get("sha256"), taille)
    if cle not in _campagnes:
        try:
            resultat = simuler_paper_trading_hors_echantillon(
                obtenir_bougies(instrument_id), instrument_id, taille
            )
        except ValueError as erreur:
            raise HTTPException(status_code=422, detail=str(erreur)) from erreur
        nb_trades = len(resultat.journal)
        campagne = CampagneHorsEchantillon(
            **resultat.model_dump(),
            taille_hors_echantillon=taille,
            nb_trades=nb_trades,
            taux_reussite=(
                round(sum(t.pnl_dollars > 0 for t in resultat.journal) / nb_trades, 3) if nb_trades else None
            ),
            rendement=round(resultat.capital_final / resultat.capital_initial - 1, 4),
            drawdown_max=round(_drawdown_max(resultat.courbe_capital), 4),
            provenance=provenance,
            avertissement=AVERTISSEMENT_RESULTAT_HISTORIQUE,
        )
        _campagnes[cle] = campagne
        depot = _obtenir_depot()
        if depot is not None:
            depot.enregistrer_campagne(
                {
                    "instrument_id": instrument_id,
                    "taille_hors_echantillon": taille,
                    "debut_zone": campagne.debut_zone_hors_echantillon,
                    "capital_initial": campagne.capital_initial,
                    "capital_final": campagne.capital_final,
                    "nb_trades": nb_trades,
                    "multiplicateur_atr": campagne.multiplicateur_atr_utilise,
                    "journal": [t.model_dump(mode="json") for t in campagne.journal],
                    "dataset_version": provenance.get("dataset_version"),
                    "sha256": provenance.get("sha256"),
                }
            )
        journaliser_decision(
            "campagne_hors_echantillon",
            instrument_id,
            {"taille": taille, "nb_trades": nb_trades, "capital_final": campagne.capital_final},
        )
    return _campagnes[cle]


@app.get("/simulation/journal", response_model=list[Evenement])
def lire_journal_simulation(
    instrument: str | None = None, limite: int | None = Query(default=None, ge=1, le=10_000)
) -> list[Evenement]:
    """Journal horodaté de la simulation : décisions, ordres ignorés (avec leur motif), entrées et sorties."""
    return _obtenir_simulation().journal(instrument, limite)


@app.get("/simulation/performance", response_model=PerformanceSimulation)
def performance_simulation() -> PerformanceSimulation:
    """Capital, résultat, taux de réussite, positions ouvertes, ordres en attente et courbe de capital."""
    return _obtenir_simulation().performance()


# ---------------------------------------------------------------------------
# D3 : WALK-FORWARD BACKTEST
# ---------------------------------------------------------------------------

def _journaliser_trades_backtest(
    instrument_id: str, trades: list[dict], position_ouverte: dict | None, id_backtest: str | None = None
) -> None:
    """Une ligne `trade_simule` par trade de la zone TEST : entrée, sortie, motif, taille, résultat.

    La position éventuellement restée ouverte en fin de données (non comptée, D-007) a sa propre ligne,
    avec le motif « non_cloturee_fin_des_donnees » et sans sortie.
    """
    commun = {"id_backtest": id_backtest} if id_backtest else {}
    for numero, trade in enumerate(trades, start=1):
        journaliser_decision(
            "trade_simule",
            instrument_id,
            {
                **commun,
                "numero": numero,
                "entree_ts": trade["entree_ts"],
                "prix_entree": round(trade["prix_entree"], 4),
                "sortie_ts": trade["sortie_ts"],
                "prix_sortie": round(trade["prix_sortie"], 4),
                "motif_sortie": trade["motif_sortie"],
                "taille": trade["taille"],
                "pnl_dollars": round(trade["pnl_dollars"], 2),
            },
        )
    if position_ouverte is not None:
        journaliser_decision(
            "trade_simule",
            instrument_id,
            {
                **commun,
                "numero": len(trades) + 1,
                "entree_ts": position_ouverte["entree_ts"],
                "prix_entree": round(position_ouverte["prix_entree"], 4),
                "sortie_ts": None,
                "prix_sortie": None,
                "motif_sortie": "non_cloturee_fin_des_donnees",
                "taille": position_ouverte["taille"],
                "pnl_dollars": None,
            },
        )


@app.get(
    "/backtest/{instrument_id}",
    response_model=ValidationBacktest,
)
def obtenir_backtest(
    instrument_id: str,
    taille_train: int = TAILLE_TRAIN_DEFAUT,
    taille_test: int = TAILLE_TEST_DEFAUT,
    capital_virtuel: float | None = None,
) -> ValidationBacktest:
    """Exécute le backtest walk-forward sur les données disponibles.

    `capital_virtuel` : facultatif (défaut : configuration de l'instrument ou DINIKA_CAPITAL_VIRTUEL, D-012).
    """
    if instrument_id not in INSTRUMENTS:
        raise HTTPException(
            status_code=404,
            detail=f"Instrument inconnu : {instrument_id}",
        )

    try:
        bougies = obtenir_bougies(instrument_id)

        resultat, trades, position_ouverte = walk_forward_backtest_detaille(
            bougies,
            instrument_id,
            taille_train,
            taille_test,
            capital_virtuel,
        )

    except HTTPException:
        raise

    except ValueError as erreur:
        raise HTTPException(
            status_code=422,
            detail=str(erreur),
        ) from erreur

    _journaliser_trades_backtest(instrument_id, trades, position_ouverte)
    journaliser_decision(
        "validation_backtest",
        instrument_id,
        {
            "sharpe": resultat.sharpe,
            "drawdown_max": resultat.drawdown_max,
            "taux_reussite": resultat.taux_reussite,
            "nb_trades": resultat.nb_trades,
            "taille_train": taille_train,
            "taille_test": taille_test,
            **_provenance_donnees(instrument_id),
        },
    )

    return resultat


@app.get("/provenance/{instrument_id}")
def obtenir_provenance(instrument_id: str) -> dict:
    """Version du dataset et SHA-256 utilisés pour les résultats d'un instrument.

    Un instrument synthétique renvoie origine_donnees='synthetique' et aucun hash.
    """
    if instrument_id not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Instrument inconnu : {instrument_id}")
    try:
        return _provenance_donnees(instrument_id)
    except ErreurIntegritePack as erreur:
        raise HTTPException(status_code=503, detail=str(erreur)) from erreur


# ---------------------------------------------------------------------------
# D4 / D7 : PORTEFEUILLE
# ---------------------------------------------------------------------------

@app.get(
    "/portefeuille",
    response_model=ResultatPortefeuille,
)
def obtenir_portefeuille(
    instruments: str = ",".join(INSTRUMENTS.keys()),
    capital_initial: float | None = None,
    plafond_exposition_ratio: float = PLAFOND_EXPOSITION_RATIO_DEFAUT,
) -> ResultatPortefeuille:
    """Simule les instruments demandés avec un plafond d'exposition partagé.

    Exemple :
        /portefeuille?instruments=GOLD,ES
    """
    instrument_ids = [
        instrument.strip()
        for instrument in instruments.split(",")
        if instrument.strip()
    ]

    inconnus = [
        instrument
        for instrument in instrument_ids
        if instrument not in INSTRUMENTS
    ]

    if inconnus:
        raise HTTPException(
            status_code=404,
            detail=f"Instrument(s) inconnu(s) : {inconnus}",
        )

    capital_initial = resoudre_capital_portefeuille(instrument_ids, capital_initial)

    try:
        bougies_par_instrument = {
            instrument_id: obtenir_bougies(instrument_id)
            for instrument_id in instrument_ids
        }

        resultat = simuler_portefeuille(
            bougies_par_instrument,
            capital_initial,
            plafond_exposition_ratio,
        )

    except HTTPException:
        raise

    except ValueError as erreur:
        raise HTTPException(
            status_code=422,
            detail=str(erreur),
        ) from erreur

    journaliser_decision(
        "validation_portefeuille",
        ",".join(instrument_ids),
        {
            "capital_final": resultat.capital_final,
            "nb_trades": len(resultat.trades),
            "nb_trades_rejetes": len(resultat.trades_rejetes),
            "plafond_exposition_ratio": plafond_exposition_ratio,
        },
    )

    return resultat


# ---------------------------------------------------------------------------
# ROUTES DE L'OFFRE TECHNIQUE §2.7 (D-032) : D2 indicateurs, D3 backtest, D4 risque.
# Elles RÉUTILISENT les calculs existants : aucune nouvelle règle quantitative.
# ---------------------------------------------------------------------------

AVERTISSEMENT_RESULTAT_HISTORIQUE = (
    "Résultat historique hors-échantillon : il ne préjuge pas des performances futures. "
    "Outil d'aide à la décision, aucune promesse de gain."
)
NB_RAPPORTS_BACKTEST_CONSERVES = 100  # mémoire du service ; perdus au redémarrage (rejouables, déterministes)

CATALOGUE_INDICATEURS = [
    {"nom": "sma_20", "description": "Moyenne mobile simple des clôtures", "methode": "pandas-ta sma"},
    {"nom": "ema_20", "description": "Moyenne mobile exponentielle des clôtures (alpha = 2 / (n + 1))",
     "methode": "pandas-ta ema"},
    {"nom": "rsi_14", "description": "Relative Strength Index, lissage de Wilder",
     "methode": "pandas-ta rsi"},
    {"nom": "macd", "description": "EMA rapide moins EMA lente des clôtures", "methode": "pandas-ta macd"},
    {"nom": "macd_signal", "description": "EMA de la ligne MACD", "methode": "pandas-ta macd"},
    {"nom": "atr_14", "description": "Average True Range, lissage de Wilder", "methode": "pandas-ta atr"},
]


def _verifier_instrument(instrument_id: str) -> None:
    if instrument_id not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Instrument inconnu : {instrument_id}")


def _nombre_ou_none(valeur) -> float | None:
    return None if valeur is None or math.isnan(valeur) else float(valeur)


@app.get("/indicateurs/catalogue")
def obtenir_catalogue_indicateurs() -> dict:
    """Catalogue D2 : indicateurs publiés, méthode, périodes et chauffe par instrument (D-032)."""
    return {
        "version_contrat": VERSION_CONTRAT_SIGNAL,
        "indicateurs": CATALOGUE_INDICATEURS,
        "instruments": {
            instrument_id: {
                "timeframe": config.timeframe_defaut,
                "origine_donnees": config.origine_donnees.value,
                "periodes": config.indicateurs.model_dump(),
                "observations_requises": observations_requises(config.indicateurs),
            }
            for instrument_id, config in INSTRUMENTS.items()
        },
    }


@app.get("/indicateurs/{instrument_id}", response_model=list[IndicateursHorodates])
def obtenir_indicateurs(
    instrument_id: str,
    horizon: int = Query(1, ge=1, le=10_000, description="Nombre de bougies les plus récentes"),
) -> list[IndicateursHorodates]:
    """Indicateurs D2 des `horizon` dernières bougies de l'historique source (pack ou API Data).

    Calcul batch (`indicators/technical.py`) ; une valeur en chauffe vaut `null`, jamais 0. Les bougies
    injectées par `POST /bougie` n'appartiennent pas à l'historique source : voir `/signal` pour la dernière.
    """
    _verifier_instrument(instrument_id)
    bougies = obtenir_bougies(instrument_id)
    try:
        df = ajouter_indicateurs(bougies_vers_dataframe(bougies), instrument_id)
    except ValueError as erreur:
        raise HTTPException(status_code=422, detail=str(erreur)) from erreur
    colonnes = list(IndicateursTechniques.model_fields)
    return [
        IndicateursHorodates(timestamp=timestamp, **{c: _nombre_ou_none(ligne[c]) for c in colonnes})
        for timestamp, ligne in df.tail(horizon).iterrows()
    ]


class AlertesInstrument(BaseModel):
    """Alertes D7 d'un instrument, calculées sur la synthèse risque (route `GET /risque/alertes`)."""

    instrument_id: str
    alertes: list[Alerte]
    duree_calcul_secondes: float


@app.get("/risque/alertes", response_model=list[AlertesInstrument])
def obtenir_alertes_risque(instruments: str | None = None) -> list[AlertesInstrument]:
    """Alertes de risque (drawdown, Sharpe, taille nulle, ATR, nombre de trades) par instrument.

    Par défaut : les instruments adossés à des données réelles. Synthèse sur les `FENETRE_MAX_BOUGIES_PACK`
    dernières bougies (D-011), capital de l'instrument (D-012).
    """
    instrument_ids = (
        [i.strip() for i in instruments.split(",") if i.strip()]
        if instruments
        else instruments_avec_donnees_reelles()
    )
    for instrument_id in instrument_ids:
        _verifier_instrument(instrument_id)
    reponse = []
    for instrument_id in instrument_ids:
        bougies = obtenir_bougies(instrument_id)
        try:
            synthese = construire_synthese_panneau_risque(
                instrument_id,
                bougies,
                donnees_issues_du_pack=_instrument_est_reel(instrument_id),
                fenetre_max_bougies=FENETRE_MAX_BOUGIES_PACK,
            )
        except ValueError as erreur:
            raise HTTPException(status_code=422, detail=f"{instrument_id} : {erreur}") from erreur
        alertes, duree = generer_alertes(synthese)
        reponse.append(
            AlertesInstrument(
                instrument_id=instrument_id, alertes=alertes, duree_calcul_secondes=round(duree, 4)
            )
        )
    journaliser_decision(
        "alertes_risque",
        ",".join(instrument_ids),
        {"nb_alertes": {r.instrument_id: len(r.alertes) for r in reponse}},
    )
    return reponse


@app.get("/risque/{instrument_id}/position", response_model=PositionRisque)
def obtenir_position_risque(
    instrument_id: str,
    capital_virtuel: float | None = Query(None, gt=0, description="Défaut : capital de l'instrument (D-012)"),
) -> PositionRisque:
    """Dimensionnement D4 sur la dernière bougie connue : taille, stop, take-profit, niveau de risque."""
    _verifier_instrument(instrument_id)
    try:
        etat = _etat_ou_chauffer(instrument_id)
        signal = _dernier_signal[instrument_id]
        risque = calculer_risque(
            etat.close_precedent, signal.indicateurs.atr_14, instrument_id, capital_virtuel
        )
    except HTTPException:
        raise
    except (ValueError, KeyError) as erreur:
        raise HTTPException(status_code=422, detail=str(erreur)) from erreur
    position = PositionRisque(
        instrument_id=instrument_id,
        timestamp=signal.timestamp,
        prix_reference=etat.close_precedent,
        risque=risque,
        niveau_risque=signal.niveau_risque,
        evaluation_risque=signal.evaluation_risque,
    )
    journaliser_decision(
        "position_risque",
        instrument_id,
        {
            "taille_position_recommandee": risque.taille_position_recommandee,
            "niveau_risque": signal.niveau_risque,
        },
    )
    return position


class DemandeBacktest(BaseModel):
    """Corps de `POST /backtest` (offre §2.7 : stratégie, période, protocole walk-forward)."""

    instrument_id: str
    strategie: Literal["croisement_close_sma20"] = "croisement_close_sma20"
    debut: datetime | None = None
    fin: datetime | None = None
    taille_train: int | None = Field(None, gt=0, description="Défaut : protocole de référence (250)")
    taille_test: int | None = Field(None, gt=0, description="Défaut : protocole de référence (60)")
    capital_virtuel: float | None = Field(None, gt=0)

    @field_validator("debut", "fin")
    @classmethod
    def date_avec_fuseau(cls, valeur: datetime | None) -> datetime | None:
        """Refuse une date naïve : les bougies sont horodatées en UTC."""
        if valeur is not None and valeur.tzinfo is None:
            raise ValueError("La date doit préciser son fuseau horaire (ex. 2020-01-01T00:00:00Z).")
        return valeur


class RapportBacktest(BaseModel):
    """Résultat enregistré d'un `POST /backtest`, relu par `GET /backtest/{id}/rapport`."""

    id_backtest: str
    cree_le: datetime
    demande: DemandeBacktest
    nb_bougies: int
    resultat: ValidationBacktest
    provenance: dict
    avertissement: str = AVERTISSEMENT_RESULTAT_HISTORIQUE


_rapports_backtest: dict[str, RapportBacktest] = {}


@app.post("/backtest", response_model=RapportBacktest, status_code=201)
def lancer_backtest(demande: DemandeBacktest) -> RapportBacktest:
    """Lance un walk-forward D3 sur une période choisie et enregistre son rapport (identifiant renvoyé)."""
    _verifier_instrument(demande.instrument_id)
    if demande.debut and demande.fin and demande.debut >= demande.fin:
        raise HTTPException(status_code=422, detail="debut doit précéder fin.")
    parametres = obtenir_config(demande.instrument_id).signal
    taille_train = demande.taille_train or parametres.taille_train_validation
    taille_test = demande.taille_test or parametres.taille_test_validation

    bougies = [
        b
        for b in obtenir_bougies(demande.instrument_id)
        if (demande.debut is None or b.timestamp >= demande.debut)
        and (demande.fin is None or b.timestamp <= demande.fin)
    ]
    try:
        resultat, trades, position_ouverte = walk_forward_backtest_detaille(
            bougies, demande.instrument_id, taille_train, taille_test, demande.capital_virtuel
        )
    except ValueError as erreur:
        raise HTTPException(status_code=422, detail=str(erreur)) from erreur

    rapport = RapportBacktest(
        id_backtest=uuid.uuid4().hex,
        cree_le=datetime.now(UTC),
        demande=demande.model_copy(update={"taille_train": taille_train, "taille_test": taille_test}),
        nb_bougies=len(bougies),
        resultat=resultat,
        provenance=_provenance_donnees(demande.instrument_id),
    )
    _rapports_backtest[rapport.id_backtest] = rapport
    while len(_rapports_backtest) > NB_RAPPORTS_BACKTEST_CONSERVES:
        _rapports_backtest.pop(next(iter(_rapports_backtest)))

    depot = _obtenir_depot()
    if depot is not None:
        depot.enregistrer_backtest(rapport, trades)
    _journaliser_trades_backtest(demande.instrument_id, trades, position_ouverte, rapport.id_backtest)
    journaliser_decision(
        "backtest_lance",
        demande.instrument_id,
        {
            "id_backtest": rapport.id_backtest,  # identifiant de corrélation du rapport
            "taille_train": taille_train,
            "taille_test": taille_test,
            "nb_bougies": len(bougies),
            "nb_trades": resultat.nb_trades,
            "taux_reussite": resultat.taux_reussite,
            "sha256": rapport.provenance.get("sha256"),
        },
    )
    return rapport


@app.get("/backtest/{id_backtest}/rapport", response_model=RapportBacktest)
def obtenir_rapport_backtest(id_backtest: str) -> RapportBacktest:
    """Relit le rapport d'un backtest lancé par `POST /backtest` (404 si inconnu ou service redémarré)."""
    if id_backtest not in _rapports_backtest:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Rapport {id_backtest} introuvable (inconnu, ou service redémarré : "
                "relancer POST /backtest)."
            ),
        )
    return _rapports_backtest[id_backtest]


# ---------------------------------------------------------------------------
# RÉCONCILIATION
# ---------------------------------------------------------------------------

class DemandeReconciliation(BaseModel):
    """Corps de POST /reconciliation : deux séries de Bougies du même instrument à comparer."""

    bougies_source_a: list[Bougie]
    bougies_source_b: list[Bougie]


@app.post(
    "/reconciliation",
    response_model=list[AnomalieReconciliation],
)
def verifier_reconciliation(
    demande: DemandeReconciliation,
    tolerance_pct: float = 0.5,
) -> list[AnomalieReconciliation]:
    """Compare deux séries de bougies provenant de sources différentes."""
    anomalies = comparer_sources(
        demande.bougies_source_a,
        demande.bougies_source_b,
        tolerance_pct,
    )

    if anomalies:
        journaliser_decision(
            "anomalie_reconciliation",
            anomalies[0].instrument_id,
            {
                "nb_anomalies": len(anomalies),
                "tolerance_pct": tolerance_pct,
            },
        )

    return anomalies


# ---------------------------------------------------------------------------
# LANCEMENT
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8002,
        reload=True,
    )


# ---------------------------------------------------------------------------
# HISTORIQUE (D-042) : lecture de la base PostgreSQL de la piste Quant
# ---------------------------------------------------------------------------

@app.get("/historique/backtests")
def historique_backtests(
    instrument_id: str | None = None, limite: int = Query(50, ge=1, le=500)
) -> list[dict]:
    """Backtests enregistrés par `POST /backtest`, du plus récent au plus ancien."""
    return _lire_base(lambda depot: depot.backtests(instrument_id, limite))


@app.get("/historique/backtests/{id_backtest}/trades")
def historique_trades(id_backtest: str) -> list[dict]:
    """Trades de la zone TEST d'un backtest enregistré."""
    lignes = _lire_base(lambda depot: depot.trades_du_backtest(id_backtest))
    if not lignes and not any(
        b["id_backtest"] == id_backtest for b in _lire_base(lambda depot: depot.backtests(limite=500))
    ):
        raise HTTPException(status_code=404, detail=f"Backtest inconnu : {id_backtest}")
    return lignes


@app.get("/historique/signaux/{instrument_id}")
def historique_signaux(instrument_id: str, limite: int = Query(50, ge=1, le=500)) -> list[dict]:
    """Derniers signaux quantitatifs publiés pour un instrument."""
    _verifier_instrument(instrument_id)
    return _lire_base(lambda depot: depot.signaux(instrument_id, limite))


@app.get("/historique/simulation")
def historique_simulation(
    instrument_id: str | None = None, limite: int = Query(100, ge=1, le=500)
) -> list[dict]:
    """Derniers événements du paper-trading D8 copiés en base."""
    return _lire_base(lambda depot: depot.evenements_simulation(instrument_id, limite))


@app.get("/historique/campagnes/{instrument_id}")
def historique_campagnes(instrument_id: str, limite: int = Query(20, ge=1, le=500)) -> list[dict]:
    """Campagnes D8 hors-échantillon enregistrées, de la plus récente à la plus ancienne."""
    _verifier_instrument(instrument_id)
    return _lire_base(lambda depot: depot.campagnes(instrument_id, limite))


@app.get("/historique/resume")
def historique_resume() -> dict[str, int]:
    """Nombre de lignes de chaque table de la base Quant."""
    return _lire_base(lambda depot: depot.resume())


# ---------------------------------------------------------------------------
# APPRENTISSAGE AUTOMATIQUE (D-043) : évaluation du filtre des signaux
# ---------------------------------------------------------------------------

_evaluations_ml: dict[tuple[str, str | None], list[dict]] = {}


@app.get("/ml/evaluation/{instrument_id}")
def evaluation_ml(instrument_id: str) -> list[dict]:
    """Règle seule contre règle + modèle (walk-forward 250/60), calculée une fois par jeu de données.

    Le calcul prend une dizaine de secondes : il est mis en cache par instrument et empreinte des données, et
    enregistré dans la base PostgreSQL si elle est configurée.
    """
    _verifier_instrument(instrument_id)
    provenance = _provenance_donnees(instrument_id)
    cle = (instrument_id, provenance.get("sha256"))
    if cle not in _evaluations_ml:
        bougies = obtenir_bougies(instrument_id)
        try:
            lignes = evaluer_filtres(bougies, instrument_id)
        except ValueError as erreur:
            raise HTTPException(status_code=422, detail=str(erreur)) from erreur
        _evaluations_ml[cle] = lignes
        depot = _obtenir_depot()
        if depot is not None:
            for ligne in lignes:
                depot.enregistrer_evaluation_ml(
                    {**{c: ligne[c] for c in CHAMPS_BASE},
                     "dataset_version": provenance.get("dataset_version"), "sha256": provenance.get("sha256")}
                )
        journaliser_decision(
            "evaluation_ml",
            instrument_id,
            {"variantes": [(ligne["modele"], ligne["sharpe"], ligne["auc"]) for ligne in lignes]},
        )
    return _evaluations_ml[cle]


# ---------------------------------------------------------------------------
# BOUGIES (D-044) : prix pour les graphiques de l'interface React
# ---------------------------------------------------------------------------

@app.get("/bougies/{instrument_id}", response_model=list[Bougie])
def obtenir_dernieres_bougies(
    instrument_id: str,
    horizon: int = Query(250, ge=1, le=10_000, description="Nombre de bougies les plus récentes"),
) -> list[Bougie]:
    """Dernières bougies de l'historique source (pack ou API Data), pour les graphiques du panneau."""
    _verifier_instrument(instrument_id)
    return sorted(obtenir_bougies(instrument_id), key=lambda bougie: bougie.timestamp)[-horizon:]


# ---------------------------------------------------------------------------
# FLUX TEMPS RÉEL DE LA PISTE DATA (D-051) : surveillance, sans décision ni ordre
# ---------------------------------------------------------------------------

_moniteurs_flux: dict[str, MoniteurFlux] = {}
_taches_flux: dict[str, asyncio.Task] = {}


def _moniteur_flux(instrument_id: str) -> MoniteurFlux:
    _verifier_instrument(instrument_id)
    if instrument_id not in _moniteurs_flux:
        raise HTTPException(
            status_code=404, detail=f"Aucun flux temps réel n'a été démarré pour {instrument_id}."
        )
    return _moniteurs_flux[instrument_id]


@app.post("/flux/{instrument_id}/demarrer")
async def demarrer_flux(
    instrument_id: str,
    horizon: Literal["1s", "1m", "1h", "1d"] = Query("1s", description="Unité de temps des barres"),
    snapshot: int = Query(300, ge=0, le=5000, description="Barres envoyées à l'ouverture (contrat Data)"),
) -> dict:
    """Se connecte au flux `/stream/{id}` de la Piste DATA (PISTE_DATA_WS_URL, clé PISTE_DATA_API_KEY).

    Un nouvel appel repart d'un moniteur vide. Les indicateurs sont calculés sur un état séparé : le signal
    quantitatif et le paper-trading D8 ne sont jamais modifiés par ce flux.
    """
    _verifier_instrument(instrument_id)
    ancienne = _taches_flux.pop(instrument_id, None)
    if ancienne is not None:
        ancienne.cancel()
    url_base, cle = configuration_flux()
    adresse, affichee = adresse_du_flux(url_base, instrument_id, horizon, snapshot, cle)
    moniteur = MoniteurFlux(instrument_id, horizon)
    moniteur.adresse_affichee = affichee
    moniteur.statut = "connexion"
    _moniteurs_flux[instrument_id] = moniteur
    _taches_flux[instrument_id] = asyncio.get_running_loop().create_task(ecouter(moniteur, adresse))
    journaliser_decision("flux_moniteur_demarre", instrument_id, {"adresse": affichee, "horizon": horizon})
    return moniteur.etat(datetime.now(UTC))


@app.post("/flux/{instrument_id}/arreter")
async def arreter_flux(instrument_id: str) -> dict:
    """Ferme la connexion au flux ; l'état observé reste consultable."""
    moniteur = _moniteur_flux(instrument_id)
    tache = _taches_flux.pop(instrument_id, None)
    if tache is not None:
        tache.cancel()
    moniteur.statut = "arrete"
    moniteur.noter(datetime.now(UTC), "arret", "Écoute arrêtée par l'utilisateur")
    journaliser_decision("flux_moniteur_arrete", instrument_id, {"compteurs": moniteur.compteurs})
    return moniteur.etat(datetime.now(UTC))


@app.get("/flux/{instrument_id}/etat")
def etat_flux(instrument_id: str, points: int = Query(300, ge=1, le=600)) -> dict:
    """État du flux : connexion, provenance, compteurs de contrôle, indicateurs D2 sur les barres reçues."""
    return _moniteur_flux(instrument_id).etat(datetime.now(UTC), points)


# ---------------------------------------------------------------------------
# D7 : SYNTHÈSE DU TABLEAU DE BORD (offre technique §2.7)
# ---------------------------------------------------------------------------

NB_BOUGIES_MARCHE = 60
_alertes_en_cache: dict[tuple[str, str], list[Alerte]] = {}


def _alertes_tableau_de_bord(instrument_id: str, bougies: list[Bougie]) -> list[Alerte]:
    """Alertes de l'instrument, recalculées seulement quand la dernière bougie change."""
    cle = (instrument_id, bougies[-1].timestamp.isoformat())
    if cle not in _alertes_en_cache:
        synthese = construire_synthese_panneau_risque(
            instrument_id,
            bougies,
            donnees_issues_du_pack=_instrument_est_reel(instrument_id),
            fenetre_max_bougies=FENETRE_MAX_BOUGIES_PACK,
        )
        _alertes_en_cache[cle] = generer_alertes(synthese)[0]
    return _alertes_en_cache[cle]


class TableauDeBord(BaseModel):
    """Vue d'ensemble D7 d'un instrument : marché, risque, décision, simulation et état des services."""

    instrument_id: str
    genere_le: datetime
    duree_calcul_secondes: float
    bandeau_avertissement: str
    libelle_origine: str
    provenance: dict
    stockage: str
    bougies: list[Bougie]
    signal: SignalQuantitatif
    alertes: list[Alerte]
    decision: SignalFusionne
    simulation: PerformanceSimulation


@app.get("/dashboard/{instrument_id}", response_model=TableauDeBord)
def obtenir_tableau_de_bord(instrument_id: str) -> TableauDeBord:
    """Toutes les données de la page D7 en une réponse (critère : moins de 3 s après la chauffe)."""
    debut = time.perf_counter()
    _verifier_instrument(instrument_id)
    try:
        _etat_ou_chauffer(instrument_id)
        bougies = sorted(obtenir_bougies(instrument_id), key=lambda bougie: bougie.timestamp)
        alertes = _alertes_tableau_de_bord(instrument_id, bougies)
    except ValueError as erreur:
        raise HTTPException(status_code=422, detail=f"{instrument_id} : {erreur}") from erreur
    signal = _dernier_signal[instrument_id]
    return TableauDeBord(
        instrument_id=instrument_id,
        genere_le=datetime.now(UTC),
        duree_calcul_secondes=round(time.perf_counter() - debut, 3),
        bandeau_avertissement=BANDEAU_AVERTISSEMENT,
        libelle_origine=libelle_origine_donnees(instrument_id),
        provenance=_provenance_donnees(instrument_id),
        stockage=_etat_stockage(),
        bougies=bougies[-NB_BOUGIES_MARCHE:],
        signal=signal,
        alertes=alertes,
        decision=lire_signal_fusionne(signal),
        simulation=_obtenir_simulation().performance(),
    )
