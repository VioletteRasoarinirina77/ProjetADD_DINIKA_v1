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
from pydantic import BaseModel, Field, field_validator

from audit.logger import execution, journaliser_decision, journaliser_requete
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
    SignalQuantitatif,
    ValidationBacktest,
)
from dashboard.alertes import Alerte, generer_alertes
from dashboard.synthese import FENETRE_MAX_BOUGIES_PACK, construire_synthese_panneau_risque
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
from paper_trading.portfolio import (
    PLAFOND_EXPOSITION_RATIO_DEFAUT,
    ResultatPortefeuille,
    simuler_portefeuille,
)
from risk.niveau_risque import evaluer_niveau_risque
from risk.position_sizing import calculer_risque
from strategy.rules import croisement_haussier

load_dotenv()

app = FastAPI(
    title="DINIKA — Piste Quant",
    description=(
        "Indicateurs techniques (D2), backtesting walk-forward (D3) "
        "et gestion du risque (D4)."
    ),
    version="0.1.0",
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

        _dernier_signal[instrument_id] = _construire_signal(
            bougies_historiques[-1],
            indicateurs,
            etat_precedent,
            etat,
            _validation_historique(instrument_id, bougies_historiques),
        )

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
) -> SignalQuantitatif:
    """Assemble le contrat « Signal quantitatif » v1.1 de `bougie` (D2 + D3 + D4, D-030)."""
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
    )


# ---------------------------------------------------------------------------
# HEALTH
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    """Sonde de disponibilité : liste les instruments configurés, sans dépendre des données."""
    return {
        "statut": "ok",
        "instruments_configures": list(INSTRUMENTS.keys()),
    }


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
