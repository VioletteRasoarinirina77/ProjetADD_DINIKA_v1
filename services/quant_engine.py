"""Orchestration du signal quantitatif D2 + D3 + D4 (contrat « Signal quantitatif » v1.1, D-030)."""

import pandas as pd

from config.instruments import obtenir_config
from contracts.schemas import Bougie, IndicateursTechniques, SignalQuantitatif, ValidationBacktest
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from risk.niveau_risque import evaluer_niveau_risque
from risk.position_sizing import calculer_risque
from strategy.rules import COLONNE_SIGNAL_ENTREE, ajouter_signaux


def _valeur_ou_none(valeur) -> float | None:
    if valeur is None or pd.isna(valeur):
        return None
    return float(valeur)


def calculer_signal_quantitatif(
    instrument_id: str,
    bougies: list[Bougie],
    capital_virtuel: float | None = None,
    validation: ValidationBacktest | None = None,
) -> SignalQuantitatif:
    """Produit le signal quantitatif de la dernière bougie : indicateurs D2, signal D3, risque D4.

    `validation` : résultat walk-forward D3 déjà calculé par l'appelant (avec son protocole). Il fournit
    `taux_reussite_historique` ; None = champ non renseigné (aucune métrique sans protocole).
    """
    config = obtenir_config(instrument_id)
    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), instrument_id))
    derniere = df.iloc[-1]
    indicateurs = IndicateursTechniques(
        sma_20=_valeur_ou_none(derniere["sma_20"]),
        ema_20=_valeur_ou_none(derniere["ema_20"]),
        rsi_14=_valeur_ou_none(derniere["rsi_14"]),
        macd=_valeur_ou_none(derniere["macd"]),
        macd_signal=_valeur_ou_none(derniere["macd_signal"]),
        atr_14=_valeur_ou_none(derniere["atr_14"]),
    )
    risque = calculer_risque(float(derniere["close"]), indicateurs.atr_14, instrument_id, capital_virtuel)
    evaluation = evaluer_niveau_risque((df["atr_14"] / df["close"]).dropna().tolist(), config.signal)
    derniere_bougie = max(bougies, key=lambda bougie: bougie.timestamp)
    return SignalQuantitatif(
        instrument_id=derniere_bougie.instrument_id,
        source=derniere_bougie.source,
        timeframe=derniere_bougie.timeframe,
        timestamp=derniere_bougie.timestamp,
        indicateurs=indicateurs,
        risque=risque,
        validation=validation,
        signal_entree=bool(derniere[COLONNE_SIGNAL_ENTREE]) if indicateurs.sma_20 is not None else None,
        taux_reussite_historique=validation.taux_reussite if validation is not None else None,
        niveau_risque=evaluation.niveau if evaluation is not None else None,
        evaluation_risque=evaluation,
    )
