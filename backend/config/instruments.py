"""Configuration paramétrique par instrument — PISTE QUANT (D2/D3/D4).

Objectif de ce fichier :
Éviter le piège classique du débutant qui code "pour un instrument" puis
duplique son code pour chaque nouvel instrument.

Tout ce qui varie d'un instrument à l'autre est isolé dans UNE configuration :
- paramètres des indicateurs ;
- source de données ;
- multiplicateur du contrat ;
- timeframe ;
- paramètres de risque.

Le code des indicateurs, du backtesting et du risque doit lire ces valeurs
ici et ne pas les recopier "en dur".
"""

import os
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class TypeSource(StrEnum):
    """Nature de la source de données."""

    FUTURE = "future"
    CFD = "cfd"
    SPOT_CRYPTO = "spot_crypto"


class OrigineDonnees(StrEnum):
    """Distingue un instrument réellement adossé à un dataset gelé livré par la.

    Piste Data (contrat de données signé, SHA-256 vérifiable, voir
    integration/pack_repository.py) d'un instrument encore synthétique,
    utilisé uniquement pour les fixtures et les tests (point de revue 4).

    Un instrument non explicitement marqué REEL_GELE ne doit jamais être
    utilisé pour produire un signal, un backtest ou un mémoire présentés
    comme fondés sur des données réelles.
    """

    REEL_GELE = "reel_gele"
    SYNTHETIQUE = "synthetique"


class ParametresIndicateurs(BaseModel):
    """Paramètres des indicateurs techniques D2."""

    periode_sma: int = Field(20, gt=0)
    periode_ema: int = Field(20, gt=0)
    periode_rsi: int = Field(14, gt=0)
    periode_atr: int = Field(14, gt=0)

    macd_rapide: int = Field(12, gt=0)
    macd_lente: int = Field(26, gt=0)
    macd_signal: int = Field(9, gt=0)


class SourceDonnees(BaseModel):
    """Une source de données associée à un instrument."""

    nom: str
    symbole: str
    type_source: TypeSource
    est_primaire: bool = False


class ParametresRisque(BaseModel):
    """Paramètres de gestion du risque D4.

    Les valeurs par défaut constituent des paramètres de travail
    et doivent être validées par l'encadreur avant d'être considérées
    comme définitivement figées.
    """

    pourcentage_risque_par_trade: float = Field(
        0.01,
        gt=0,
        le=0.05,
    )

    multiplicateur_atr_stop: float = Field(
        2.0,
        gt=0,
    )

    ratio_risque_gain: float = Field(
        2.0,
        gt=0,
    )

    # Limite optionnelle de l'exposition notionnelle
    # exprimée en pourcentage du capital.
    # None = aucune limite activée.
    exposition_max_pourcentage_capital: float | None = Field(
        default=None,
        gt=0,
    )

    # Perte maximale globale (D-028), en % du plus haut du capital RÉALISÉ : au-delà, aucune nouvelle
    # entrée n'est ouverte (les positions en cours gardent leurs stops) ; les entrées reprennent quand le
    # capital remonte sous la limite. None = coupe-circuit désactivé (défaut ; valeur à fixer par
    # l'encadreur).
    perte_max_globale_pourcentage: float | None = Field(
        default=None,
        gt=0,
        lt=100,
    )

    # Grille de calibration D3 du multiplicateur ATR du stop : le walk-forward retient, sur chaque TRAIN,
    # la valeur de meilleur Sharpe. Valeurs de travail, à valider par l'encadreur (point A4).
    candidats_multiplicateur_atr: list[float] = Field(
        default_factory=lambda: [1.5, 2.0, 2.5, 3.0],
        min_length=1,
    )

    @model_validator(mode="after")
    def candidats_strictement_positifs(self):
        """Refuse un multiplicateur candidat nul ou négatif (stop au prix d'entrée ou au-dessus)."""
        if any(k <= 0 for k in self.candidats_multiplicateur_atr):
            raise ValueError(
                f"candidats_multiplicateur_atr doit ne contenir que des valeurs > 0 "
                f"(reçu : {self.candidats_multiplicateur_atr})."
            )
        return self


# Fenêtres walk-forward par défaut (protocole court) : `walk_forward_backtest`, `GET /backtest/{id}`
# et le panneau D7.
# Le protocole de référence du rapport D3 et du taux de réussite transmis à D6 reste 250/60
# (`ParametresSignalQuantitatif`). Choisir entre les deux pour le panneau est une décision en attente.
TAILLE_TRAIN_DEFAUT = 60
TAILLE_TEST_DEFAUT = 20


class ParametresSignalQuantitatif(BaseModel):
    """Paramètres des champs du contrat « Signal quantitatif » v1.1 (D-030), valeurs de travail à valider.

    - niveau de risque (D4) : percentile de l'ATR rapporté au prix parmi les `fenetre_percentile_volatilite`
      dernières séances ; sous `seuil_risque_faible` -> faible, au-dessus de `seuil_risque_eleve` -> élevé ;
    - taux de réussite historique (D3) : walk-forward `taille_train_validation` / `taille_test_validation`
      (référence du rapport D3).
    """

    fenetre_percentile_volatilite: int = Field(250, ge=2)
    seuil_risque_faible: float = Field(0.33, gt=0, lt=1)
    seuil_risque_eleve: float = Field(0.66, gt=0, lt=1)
    taille_train_validation: int = Field(250, gt=0)
    taille_test_validation: int = Field(60, gt=0)

    @model_validator(mode="after")
    def seuils_ordonnes(self):
        """Le seuil « faible » doit être strictement inférieur au seuil « élevé »."""
        if self.seuil_risque_faible >= self.seuil_risque_eleve:
            raise ValueError(
                f"seuil_risque_faible ({self.seuil_risque_faible}) doit être < "
                f"seuil_risque_eleve ({self.seuil_risque_eleve})."
            )
        return self


class InstrumentConfig(BaseModel):
    """Configuration complète d'un instrument."""

    instrument_id: str

    # Nom affiché par les interfaces (D7, React). Purement descriptif.
    libelle: str | None = None

    indicateurs: ParametresIndicateurs = Field(
        default_factory=ParametresIndicateurs
    )

    devise: str = "USD"

    multiplicateur_contrat: float

    timeframe_defaut: str = "1h"

    spread_points: float = Field(
        0.5,
        ge=0,
    )

    # Commission de courtage en dollars par contrat et par aller-retour (D-031), déduite du PnL en dollars
    # en plus du spread. 0 par défaut : résultats de référence inchangés tant que l'encadreur ne fixe pas
    # la valeur. Le PnL en points (taux de réussite) n'en dépend pas : il mesure la qualité du signal.
    commission_par_contrat_dollars: float = Field(0.0, ge=0)

    # Plus petit écart de prix négociable (D-045). La distance du stop est arrondie à un nombre entier de
    # ticks, vers le haut : le risque engagé ne dépasse jamais la limite par trade. None = pas d'arrondi.
    taille_tick: float | None = Field(None, gt=0)

    sources: list[SourceDonnees]

    risque: ParametresRisque = Field(
        default_factory=ParametresRisque
    )

    signal: ParametresSignalQuantitatif = Field(default_factory=ParametresSignalQuantitatif)

    # Capital virtuel par défaut de l'instrument (D-012) : configurable, jamais figé dans le code
    # de calcul. Le dimensionnement reste automatique (nombre ENTIER de contrats, 1 % de risque).
    capital_virtuel_defaut: float = Field(10_000.0, gt=0)

    # Défaut volontairement prudent : un instrument ajouté sans préciser ce
    # champ est traité comme SYNTHETIQUE tant qu'un pack gelé réel n'a pas
    # été livré et vérifié -- jamais l'inverse.
    origine_donnees: OrigineDonnees = OrigineDonnees.SYNTHETIQUE

    # Empreinte SHA-256 OFFICIELLE du dataset gelé accepté pour cet instrument (D-024). Le manifest du pack
    # prouve seulement que le CSV n'a pas changé DEPUIS le manifest ; cette valeur, versionnée avec le code,
    # refuse aussi un pack dont le CSV ET le manifest auraient été modifiés ensemble. Une nouvelle version
    # du dataset exige donc une modification explicite (et tracée) de cette valeur. None = aucun pack réel.
    sha256_dataset_attendu: str | None = None
    # Autres versions gelées acceptées, par numéro de version du manifest (D-039). Une version absente de ce
    # dictionnaire reste contrôlée contre `sha256_dataset_attendu`, donc refusée si son CSV diffère.
    sha256_autres_versions: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def une_seule_source_primaire(self):
        """Un instrument doit avoir exactement une source primaire."""
        primaires = [
            source
            for source in self.sources
            if source.est_primaire
        ]

        if len(primaires) != 1:
            raise ValueError(
                f"{self.instrument_id} doit avoir EXACTEMENT une source "
                f"primaire (trouvé: {len(primaires)}). "
                f"Corrige la config avant de continuer."
            )

        return self

    def source_primaire(self) -> SourceDonnees:
        """Retourne la source primaire de l'instrument."""
        return next(
            source
            for source in self.sources
            if source.est_primaire
        )


# ---------------------------------------------------------------------------
# REGISTRE DES INSTRUMENTS
# ---------------------------------------------------------------------------

INSTRUMENTS: dict[str, InstrumentConfig] = {
    "GOLD": InstrumentConfig(
        instrument_id="GOLD",
        libelle="Or — COMEX GC (synthétique)",
        multiplicateur_contrat=100.0,
        taille_tick=0.10,  # COMEX GC : 0,10 $ l'once
        timeframe_defaut="1h",
        spread_points=0.30,

        sources=[
            SourceDonnees(
                nom="COMEX",
                symbole="GC",
                type_source=TypeSource.FUTURE,
                est_primaire=True,
            ),
            SourceDonnees(
                nom="OANDA",
                symbole="XAUUSD",
                type_source=TypeSource.CFD,
                est_primaire=False,
            ),
        ],

        risque=ParametresRisque(
            pourcentage_risque_par_trade=0.01,
            multiplicateur_atr_stop=2.0,
            ratio_risque_gain=2.0,
        ),

        # Aucun pack gelé COMEX livré à ce jour -- GOLD ne sert que pour les
        # fixtures/tests (fixtures/backtest/bougies_gold_*.json), jamais pour
        # un résultat présenté comme réel dans un mémoire ou un backtest final.
        origine_donnees=OrigineDonnees.SYNTHETIQUE,
    ),

    "ES": InstrumentConfig(
        instrument_id="ES",
        libelle="E-mini S&P 500 — CME",
        multiplicateur_contrat=50.0,
        taille_tick=0.25,  # CME ES : 0,25 point = 12,50 $ par contrat
        timeframe_defaut="1D",
        spread_points=0.50,

        indicateurs=ParametresIndicateurs(
            periode_sma=20,
            periode_ema=20,
            periode_rsi=14,
            periode_atr=14,
            macd_rapide=12,
            macd_lente=26,
            macd_signal=9,
        ),

        sources=[
            SourceDonnees(
                nom="databento",
                symbole="ES.v.0",
                type_source=TypeSource.FUTURE,
                est_primaire=True,
            ),
        ],

        risque=ParametresRisque(
            pourcentage_risque_par_trade=0.01,
            multiplicateur_atr_stop=2.5,
            ratio_risque_gain=2.0,
            # Décisions raisonnées de la Piste Quant du 2026-10-23 (à présenter à l'encadreur) :
            # - D-028 : 10 % = environ 10 pertes pleines consécutives à 1 % ; drawdowns mesurés de 6,1 % à
            #   8,4 % selon le protocole, donc le coupe-circuit ne se déclenche pas sur l'historique ES ;
            # - pas de levier sur un seul trade : exposition notionnelle <= 100 % du capital. Sans effet en
            #   250/60 ; réduit quelques tailles en 60/20 et 500/120, quand la calibration retient un stop
            #   serré (mesures du 2026-10-23, docs/decisions.md D-034).
            perte_max_globale_pourcentage=10.0,
            exposition_max_pourcentage_capital=100.0,
        ),

        # D-031 (décision raisonnée du 2026-10-23) : ordre de grandeur des frais courtier + bourse +
        # compensation d'un aller-retour ES ; source précise à citer dans le mémoire. Effet mesuré en
        # 250/60 : Sharpe 0,533 -> 0,529, taux de réussite inchangé (calculé en points).
        commission_par_contrat_dollars=5.0,

        # D-012 : contrat ES standard (50 $/point), 1 % de risque par trade, taille automatique.
        # Un contrat ES représente ~7 700 $ de risque (stop 2,5 x ATR) : il faut ~770 000 $ pour qu'il
        # passe sous 1 % ; 2 M$ garde une taille >= 1 sur 78 des 79 trades historiques (mesuré, k = 2,5).
        # Valeur modifiable ici, par DINIKA_CAPITAL_VIRTUEL ou par paramètre d'appel.
        capital_virtuel_defaut=2_000_000.0,

        # Dataset gelé v1.0 réellement livré par la Piste Data et vérifié par
        # SHA-256 (voir integration/pack_repository.py et
        # fixtures/integration/pack_es_v1/reproducibility/DATASET_MANIFEST.json).
        origine_donnees=OrigineDonnees.REEL_GELE,
        # DINIKA_ES_QUANT_PACK v1.0 (reproducibility/DATASET_MANIFEST.json et ES_METADATA.json du pack).
        sha256_dataset_attendu="23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac",
        # Pack v1.2 (jours de roll corrigés, réponse Data du 2026-10-26) : livré par ZIP privé, gardé HORS
        # de Git (licence Databento, DA6), désigné par DINIKA_PACK_DIR. Empreinte du manifest et du CHANGELOG.
        sha256_autres_versions={"1.2": "70e3e5eeba7535ebfdee97d293a2c8f2716cafc8467a2e16f017114aeab07195"},
    ),
}


VARIABLE_ENV_CAPITAL = "DINIKA_CAPITAL_VIRTUEL"

# D-025 : les instruments SYNTHETIQUES (fixtures) ne sont servis par l'API que sur autorisation explicite.
VARIABLE_ENV_SYNTHETIQUE = "DINIKA_AUTORISER_SYNTHETIQUE"
_VALEURS_VRAIES = {"1", "true", "oui", "yes"}


def synthetique_autorise() -> bool:
    """Vrai si `DINIKA_AUTORISER_SYNTHETIQUE` vaut 1/true/oui/yes (insensible à la casse) ; faux sinon."""
    return os.getenv(VARIABLE_ENV_SYNTHETIQUE, "").strip().lower() in _VALEURS_VRAIES


def resoudre_capital_virtuel(instrument_id: str, capital_virtuel: float | None = None) -> float:
    """Capital virtuel effectif (D-012). Priorité : valeur explicite > variable d'environnement.

    `DINIKA_CAPITAL_VIRTUEL` > `capital_virtuel_defaut` de l'instrument dans ce registre.
    """
    if capital_virtuel is not None:
        return float(capital_virtuel)
    valeur_env = os.getenv(VARIABLE_ENV_CAPITAL)
    if valeur_env:
        try:
            capital = float(valeur_env)
        except ValueError as erreur:
            raise ValueError(f"{VARIABLE_ENV_CAPITAL} doit être un nombre, reçu : {valeur_env!r}") from erreur
        if capital <= 0:
            raise ValueError(f"{VARIABLE_ENV_CAPITAL} doit être strictement positif.")
        return capital
    return obtenir_config(instrument_id).capital_virtuel_defaut


def resoudre_capital_portefeuille(instrument_ids: list[str], capital: float | None = None) -> float:
    """Capital d'un portefeuille multi-instruments : valeur explicite > variable d'environnement >.

    plus grand `capital_virtuel_defaut` des instruments demandés (capital partagé).
    """
    if capital is not None or os.getenv(VARIABLE_ENV_CAPITAL):
        return resoudre_capital_virtuel(instrument_ids[0] if instrument_ids else "ES", capital)
    return max((obtenir_config(i).capital_virtuel_defaut for i in instrument_ids), default=10_000.0)


def instruments_avec_donnees_reelles() -> list[str]:
    """Liste les instruments adossés à un dataset gelé réel (par opposition aux.

    instruments synthétiques utilisés uniquement en fixtures/tests).

    Point d'entrée à utiliser par tout code -- dashboard, rapport de
    backtest, mémoire -- avant de présenter un résultat comme fondé sur des
    données réelles plutôt que sur des fixtures de développement.
    """
    return [
        instrument_id
        for instrument_id, config in INSTRUMENTS.items()
        if config.origine_donnees is OrigineDonnees.REEL_GELE
    ]


def obtenir_config(instrument_id: str) -> InstrumentConfig:
    """Point d'entrée unique utilisé par D2/D3/D4."""
    if instrument_id not in INSTRUMENTS:
        raise KeyError(
            f"Instrument inconnu : {instrument_id}. "
            f"Ajoute-le au registre INSTRUMENTS."
        )

    return INSTRUMENTS[instrument_id]


if __name__ == "__main__":
    for iid in INSTRUMENTS:
        cfg = obtenir_config(iid)

        print(
            f"{iid}: source primaire = "
            f"{cfg.source_primaire().nom}:"
            f"{cfg.source_primaire().symbole}, "
            f"risque = "
            f"{cfg.risque.pourcentage_risque_par_trade:.0%} "
            f"par trade"
        )
