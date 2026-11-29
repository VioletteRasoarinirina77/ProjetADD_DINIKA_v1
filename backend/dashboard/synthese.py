"""Synthèse du panneau Risque/Quant (D7) -- logique pure, sans Streamlit.

Pourquoi ce module existe : la logique de calcul du panneau était mêlée aux
appels Streamlit, donc impossible à tester automatiquement. Deux critères du
CDC (D7) ne pouvaient donc pas être vérifiés :

- synthèse affichée en moins de 3 secondes ;
- bandeau d'avertissement permanent.

Ici, tout est calculable et testable sans interface. `panel_quant.py` se
contente d'afficher ce que ce module produit.
"""

import hashlib
import time

from pydantic import BaseModel

from backtest.walk_forward import walk_forward_backtest
from config.instruments import TAILLE_TEST_DEFAUT, TAILLE_TRAIN_DEFAUT, OrigineDonnees, obtenir_config
from contracts.schemas import Bougie, ParametresRisqueCalcules, SignalQuantitatif
from paper_trading.simulator import separer_validation_et_hors_echantillon
from services.quant_engine import calculer_signal_quantitatif

# Bandeau exigé par la charte éthique du projet : affiché EN HAUT du panneau,
# en permanence, quelles que soient les données.
BANDEAU_AVERTISSEMENT = (
    "⚠️ Outil d'aide à la décision — aucune exécution d'ordre réel, aucune promesse "
    "de gain. Validation en simulation (paper-trading) uniquement."
)

LIBELLE_ORIGINE = {
    OrigineDonnees.REEL_GELE: "Données réelles gelées (pack Piste Data, SHA-256 vérifié)",
    OrigineDonnees.SYNTHETIQUE: "Données SYNTHÉTIQUES de démonstration — aucun résultat réel",
}

SEUIL_SYNTHESE_SECONDES = 3.0  # critère CDC D7
TAILLE_HORS_ECHANTILLON_PANNEAU = 60
# D-011 : sur le pack réel (4453 bougies), le walk-forward complet dépasse le seuil CDC de 3 s ; la synthèse
# (panneau D7, route /risque/alertes) travaille sur les dernières bougies. Valeur définie ici seulement.
FENETRE_MAX_BOUGIES_PACK = 1000


class SynthesePanneauRisque(BaseModel):
    """Tout ce que le panneau Risque affiche, prêt à être rendu."""

    instrument_id: str
    origine_donnees: OrigineDonnees
    libelle_origine: str
    signal: SignalQuantitatif
    sharpe: float | None
    drawdown_max: float | None
    taux_reussite: float | None
    nb_trades: int
    nb_bougies_analysees: int
    duree_calcul_secondes: float
    taille_train: int = TAILLE_TRAIN_DEFAUT
    taille_test: int = TAILLE_TEST_DEFAUT
    explication_taille_nulle: str | None = None
    bandeau_avertissement: str = BANDEAU_AVERTISSEMENT


def protocole_panneau(instrument_id: str, donnees_issues_du_pack: bool) -> tuple[int, int]:
    """Fenêtres (train, test) du walk-forward de la synthèse D7 (décision raisonnée du 2026-10-23).

    Sur un pack réel : le protocole de référence du rapport D3 et du taux de réussite transmis à D6
    (250/60), pour qu'un seul protocole soit affiché partout. Sur les fixtures de démonstration, trop
    courtes pour 250/60 (150 ou 300 bougies) : le protocole court par défaut (60/20).
    """
    config = obtenir_config(instrument_id)
    if donnees_issues_du_pack and config.origine_donnees is OrigineDonnees.REEL_GELE:
        return config.signal.taille_train_validation, config.signal.taille_test_validation
    return TAILLE_TRAIN_DEFAUT, TAILLE_TEST_DEFAUT


CHAMPS_BOUGIE = tuple(Bougie.model_fields)


def empreinte_bougies(bougies: list[Bougie], fenetre_max_bougies: int | None = None) -> tuple[int, str]:
    """Empreinte SHA-256 de la partie de la série que `construire_synthese_panneau_risque` utilise.

    Sert de clé de cache au panneau D7 : tous les champs de chaque bougie de la fenêtre utilisée
    entrent dans le calcul, donc une bougie modifiée au milieu de la série change l'empreinte ; une
    bougie hors de la fenêtre (non utilisée) ne la change pas. Coût mesuré : environ 5 ms pour 1 000 bougies.
    """
    serie = bougies[-fenetre_max_bougies:] if fenetre_max_bougies is not None else bougies
    hachage = hashlib.sha256()
    for bougie in serie:
        hachage.update(repr(tuple(getattr(bougie, champ) for champ in CHAMPS_BOUGIE)).encode())
    return len(serie), hachage.hexdigest()


def libelle_origine_donnees(instrument_id: str) -> str:
    """Libellé honnête de l'origine des données d'un instrument (point 4)."""
    return LIBELLE_ORIGINE[obtenir_config(instrument_id).origine_donnees]


def expliquer_taille_nulle(instrument_id: str, risque: ParametresRisqueCalcules) -> str | None:
    """Explique, chiffres à l'appui, pourquoi aucun contrat n'est recommandé (sinon None).

    La taille est un ENTIER de contrats (jamais une fraction) : si le risque d'UN contrat dépasse le
    risque autorisé par trade, la taille est 0. Sans explication, un « 0 » affiché est incompréhensible.
    """
    if risque.taille_position_recommandee != 0:
        return None
    if risque.risque_par_contrat <= 0:
        return "0 contrat : ATR indisponible (historique trop court pour dimensionner le risque)."
    config = obtenir_config(instrument_id)
    pourcentage = config.risque.pourcentage_risque_par_trade
    capital_minimal = risque.risque_par_contrat / pourcentage
    plafond_pct = config.risque.exposition_max_pourcentage_capital
    if plafond_pct is not None:
        # Prix d'entrée retrouvé depuis le stop : stop = entrée − distance,
        # distance = risque par contrat / multiplicateur.
        valeur_contrat = risque.stop_loss * config.multiplicateur_contrat + risque.risque_par_contrat
        capital_minimal = max(capital_minimal, valeur_contrat / (plafond_pct / 100.0))
        if risque.exposition_limitee and risque.risque_par_contrat <= risque.risque_max_dollars:
            # Le risque autorise au moins un contrat : c'est le plafond d'exposition (pas de levier)
            # qui bloque.
            return (
                f"0 contrat recommandé : la valeur d'UN contrat ({valeur_contrat:,.0f} $) dépasse le plafond "
                f"d'exposition par trade ({risque.exposition_max_dollars:,.0f} $ = {plafond_pct:g} % de "
                f"{risque.capital_virtuel:,.0f} $, aucun levier sur un seul trade). Capital virtuel minimal "
                f"pour 1 contrat avec cette configuration : environ {capital_minimal:,.0f} $."
            )
    return (
        f"0 contrat recommandé : le risque d'UN contrat ({risque.risque_par_contrat:,.0f} $) dépasse le "
        f"risque autorisé par trade ({risque.risque_max_dollars:,.0f} $ = {pourcentage:.0%} de "
        f"{risque.capital_virtuel:,.0f} $). Capital virtuel minimal pour 1 contrat avec cette "
        f"configuration : environ {capital_minimal:,.0f} $."
    )


def construire_synthese_panneau_risque(
    instrument_id: str,
    bougies: list[Bougie],
    taille_hors_echantillon: int = TAILLE_HORS_ECHANTILLON_PANNEAU,
    donnees_issues_du_pack: bool = False,
    capital_virtuel: float | None = None,
    fenetre_max_bougies: int | None = None,
) -> SynthesePanneauRisque:
    """Calcule le signal (D2 + D4) et la validation walk-forward (D3).

    `capital_virtuel` : None = capital de l'instrument résolu selon D-012 (2 000 000 $ pour ES).

    Le walk-forward n'utilise que la zone de validation : la zone
    hors-échantillon reste réservée à D8 (aucune fuite d'information).

    `donnees_issues_du_pack` : l'origine affichée est celle des données
    RÉELLEMENT chargées, pas seulement celle déclarée dans la config. Un
    instrument marqué réel mais alimenté par une fixture est présenté comme
    synthétique -- on ne laisse jamais croire à un résultat réel qui n'en est pas un.
    """
    debut = time.perf_counter()
    config = obtenir_config(instrument_id)
    origine = (
        OrigineDonnees.REEL_GELE
        if donnees_issues_du_pack and config.origine_donnees is OrigineDonnees.REEL_GELE
        else OrigineDonnees.SYNTHETIQUE
    )

    if fenetre_max_bougies is not None:
        # Fenêtre glissante sur les bougies les plus RÉCENTES : garde la synthèse sous le seuil CDC
        # de 3 s sur un long historique. Aucun trou n'est créé : c'est une coupe de la série.
        bougies = bougies[-fenetre_max_bougies:]

    zone_validation, _ = separer_validation_et_hors_echantillon(bougies, taille_hors_echantillon)
    taille_train, taille_test = protocole_panneau(instrument_id, donnees_issues_du_pack)
    backtest = walk_forward_backtest(
        zone_validation, instrument_id, taille_train, taille_test, capital_virtuel=capital_virtuel
    )
    signal = calculer_signal_quantitatif(instrument_id, bougies, capital_virtuel, validation=backtest)

    return SynthesePanneauRisque(
        instrument_id=instrument_id,
        origine_donnees=origine,
        libelle_origine=LIBELLE_ORIGINE[origine],
        signal=signal,
        sharpe=backtest.sharpe,
        drawdown_max=backtest.drawdown_max,
        taux_reussite=backtest.taux_reussite,
        nb_trades=backtest.nb_trades,
        nb_bougies_analysees=len(bougies),
        taille_train=taille_train,
        taille_test=taille_test,
        explication_taille_nulle=expliquer_taille_nulle(instrument_id, signal.risque),
        duree_calcul_secondes=round(time.perf_counter() - debut, 4),
    )
