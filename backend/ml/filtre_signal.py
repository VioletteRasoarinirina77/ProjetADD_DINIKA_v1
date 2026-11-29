"""Filtre d'apprentissage automatique des signaux d'entrée (D-043), évalué sans fuite du futur.

Question posée : parmi les croisements haussiers Close / SMA-20 (règle D3), un modèle peut-il reconnaître
ceux qui mènent plus souvent au take-profit, avec des caractéristiques connues à la clôture du signal ?

1. Caractéristiques (bougie du signal, D2) : RSI-14, ATR / Close, écart Close / SMA-20, histogramme
   MACD / Close, rendement sur 5 séances. Aucune information postérieure à la clôture du signal.
2. Étiquette : le trade hypothétique ouvert à l'Open de la bougie d'après (stop k x ATR, take-profit
   2k x ATR, k = multiplicateur par défaut de la configuration) atteint-il son take-profit avant son stop ?
   Mêmes règles de sortie que le simulateur (`prix_de_sortie` : stop prioritaire, gap subi). La position
   de la bougie où l'étiquette devient connue (bougie de sortie) est conservée.
3. Apprentissage en fenêtre élargie : avant chaque fenêtre TEST, le modèle n'apprend que sur les signaux
   antérieurs dont l'étiquette était CONNUE au début de la fenêtre (sortie strictement antérieure) ; il
   prédit ensuite les signaux de la fenêtre et ne garde que ceux dont la probabilité atteint le seuil.
4. Le reste du backtest est inchangé (calibration de k sur TRAIN, coûts, risque) : seule la colonne de
   signal de la zone TEST est filtrée (`walk_forward_backtest_detaille(..., filtre_signaux=...)`).

Les modèles sont déterministes (graine fixée) : deux exécutions donnent les mêmes résultats.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config.instruments import obtenir_config
from paper_trading.portfolio import prix_de_sortie
from strategy.rules import COLONNE_SIGNAL_ENTREE

CARACTERISTIQUES = ["rsi_14", "atr_pourcentage", "ecart_sma_20", "histogramme_macd", "rendement_5j"]
NB_EXEMPLES_MIN = 30
SEUIL_DEFAUT = 0.5

MODELES: dict[str, Callable[[], object]] = {
    "regression_logistique": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
    "gradient_boosting": lambda: GradientBoostingClassifier(
        n_estimators=100, max_depth=2, learning_rate=0.05, random_state=0
    ),
}


def caracteristiques(df: pd.DataFrame) -> pd.DataFrame:
    """Caractéristiques de chaque bougie, calculées à partir des indicateurs D2 et des clôtures passées."""
    close = df["close"]
    return pd.DataFrame(
        {
            "rsi_14": df["rsi_14"],
            "atr_pourcentage": df["atr_14"] / close,
            "ecart_sma_20": close / df["sma_20"] - 1.0,
            "histogramme_macd": (df["macd"] - df["macd_signal"]) / close,
            "rendement_5j": close / close.shift(5) - 1.0,
        },
        index=df.index,
    )


def etiqueter_signaux(df: pd.DataFrame, instrument_id: str, k: float | None = None) -> pd.DataFrame:
    """Étiquette (1 = take-profit atteint avant le stop) et position de la bougie où elle devient connue.

    Signaux sans issue avant la fin des données : étiquette absente (jamais devinée).
    """
    config = obtenir_config(instrument_id)
    k = k if k is not None else config.risque.multiplicateur_atr_stop
    ratio = config.risque.ratio_risque_gain
    ouvertures, hauts, bas = df["open"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy()
    atrs = df["atr_14"].to_numpy()
    signaux = df[COLONNE_SIGNAL_ENTREE].fillna(False).to_numpy(dtype=bool)
    lignes = []
    for i in np.flatnonzero(signaux):
        if i + 1 >= len(df) or math.isnan(atrs[i]) or atrs[i] <= 0:
            continue
        entree = float(ouvertures[i + 1])
        stop, take_profit = entree - k * atrs[i], entree + ratio * k * atrs[i]
        for j in range(i + 1, len(df)):
            sortie = prix_de_sortie(float(ouvertures[j]), float(hauts[j]), float(bas[j]), stop, take_profit)
            if sortie is not None:
                lignes.append({"position": int(i), "gagnant": int(sortie >= take_profit), "connu_a": int(j)})
                break
    return pd.DataFrame(lignes, columns=["position", "gagnant", "connu_a"])


@dataclass
class TraceFiltre:
    """Probabilités prédites sur la zone TEST, pour l'évaluation (AUC, part de gagnants)."""

    positions: list[int] = field(default_factory=list)
    probabilites: list[float] = field(default_factory=list)
    fenetres_sans_modele: int = 0


def construire_filtre(
    instrument_id: str, nom_modele: str, seuil: float = SEUIL_DEFAUT, trace: TraceFiltre | None = None
) -> Callable[[pd.DataFrame, int, int], pd.Series]:
    """Filtre pour `walk_forward_backtest_detaille(..., filtre_signaux=...)`."""
    if nom_modele not in MODELES:
        raise ValueError(f"Modèle inconnu : {nom_modele!r} (attendu : {sorted(MODELES)}).")

    def filtrer(df: pd.DataFrame, taille_train: int, taille_test: int) -> pd.Series:
        signal = df[COLONNE_SIGNAL_ENTREE].fillna(False).astype(bool).copy()
        x = caracteristiques(df)
        etiquettes = etiqueter_signaux(df, instrument_id)
        nb_fenetres = (len(df) - taille_train) // taille_test
        for w in range(nb_fenetres):
            debut, fin = taille_train + w * taille_test, taille_train + (w + 1) * taille_test
            connus = etiquettes[(etiquettes["connu_a"] < debut)]
            connus = connus[x.iloc[connus["position"]].notna().all(axis=1).to_numpy()]
            a_predire = [p for p in range(debut, fin) if signal.iloc[p]]
            if not a_predire:
                continue
            if len(connus) < NB_EXEMPLES_MIN or connus["gagnant"].nunique() < 2:
                if trace is not None:
                    trace.fenetres_sans_modele += 1
                continue  # pas assez d'historique : la règle seule s'applique (aucun signal retiré)
            modele = MODELES[nom_modele]()
            modele.fit(x.iloc[connus["position"]].to_numpy(), connus["gagnant"].to_numpy())
            x_test = x.iloc[a_predire]
            valides = x_test.notna().all(axis=1).to_numpy()
            probabilites = np.full(len(a_predire), np.nan)
            if valides.any():
                probabilites[valides] = modele.predict_proba(x_test[valides].to_numpy())[:, 1]
            for position, p in zip(a_predire, probabilites, strict=True):
                if not math.isnan(p):
                    signal.iloc[position] = bool(p >= seuil)
                    if trace is not None:
                        trace.positions.append(position)
                        trace.probabilites.append(float(p))
        return signal

    return filtrer


def auc_des_predictions(df: pd.DataFrame, instrument_id: str, trace: TraceFiltre) -> float | None:
    """AUC des probabilités prédites sur la zone TEST, contre les issues réelles (None si non calculable)."""
    etiquettes = etiqueter_signaux(df, instrument_id).set_index("position")["gagnant"]
    paires = [(etiquettes[p], prob) for p, prob in zip(trace.positions, trace.probabilites, strict=True)
              if p in etiquettes.index]
    if len(paires) < 2 or len({y for y, _ in paires}) < 2:
        return None
    y, prob = zip(*paires, strict=True)
    return float(roc_auc_score(list(y), list(prob)))
