"""Panneau Quant (D7).

Deux blocs volontairement séparés dans ce fichier :

1. afficher_panneau_risque_quant() -- LE panneau au sens strict de l'offre
   technique (§5.1 Sprint 3 : "chacune son panneau (marché / risque /
   sentiment)"). Le tien = risque. C'est une fonction RÉUTILISABLE : le jour
   de l'assemblage réel avec Harimamy (marché) et Oly (sentiment), on
   l'appelle directement dans leur mise en page à trois colonnes, sans
   copier-coller le reste de ce fichier.

2. Le corps du script (sélecteur d'instrument, D8, vue portefeuille) --
   une DÉMONSTRATION ÉLARGIE pour visualiser ton travail en attendant
   l'assemblage réel. D8 et la vue portefeuille sont un travail COMMUN aux
   trois pistes (pas "ton panneau" au sens strict), donc affichés à part,
   étiquetés comme tels, pas mélangés au panneau risque lui-même.

Ne modifie AUCUN fichier de D2/D3/D4/D8 -- se contente de les appeler et
d'afficher leurs résultats. Respecte le critère d'acceptation du CDC :
synthèse affichée en moins de 3 secondes, bandeau d'avertissement permanent.

Lancer avec :
    streamlit run dashboard/panel_quant.py
"""

import json
import sys
import time
from pathlib import Path

# streamlit run n'ajoute au chemin Python QUE le dossier du script (dashboard/),
# jamais la racine du projet -- contrairement a "python -m ...". Sans cette ligne,
# "from backtest.walk_forward import ..." echoue avec ModuleNotFoundError, car
# Python ne sait pas ou trouver le dossier backtest/ (un niveau au-dessus).
sys.path.insert(0, str(Path(__file__).parent.parent))

import altair as alt
import pandas as pd
import streamlit as st

from config.instruments import (
    INSTRUMENTS,
    TAILLE_TEST_DEFAUT,
    TAILLE_TRAIN_DEFAUT,
    OrigineDonnees,
    instruments_avec_donnees_reelles,
    obtenir_config,
    resoudre_capital_virtuel,
)
from contracts.schemas import Bougie, NiveauRisque
from dashboard.alertes import NiveauAlerte, generer_alertes
from dashboard.synthese import (
    BANDEAU_AVERTISSEMENT,
    FENETRE_MAX_BOUGIES_PACK,
    TAILLE_HORS_ECHANTILLON_PANNEAU,
    SynthesePanneauRisque,
    construire_synthese_panneau_risque,
    empreinte_bougies,
    protocole_panneau,
)
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration import source_pack
from paper_trading.portfolio import simuler_portefeuille
from paper_trading.simulator import (
    simuler_paper_trading_hors_echantillon,
)

SOURCE_FIXTURES = "Fixtures synthétiques (démonstration)"
SOURCE_PACK = "Pack réel gelé v1.0 (SHA-256 vérifié)"
# Sur le pack réel (4453 bougies), le walk-forward complet dépasse le seuil CDC de 3 s : le panneau
# travaille sur les dernières bougies (~4 ans de séances). Limite affichée à l'écran (D-011).
FENETRE_PANNEAU_PACK = FENETRE_MAX_BOUGIES_PACK
# Durées proposées pour la démonstration D8 : 60 = réglage historique du panneau ; 250 et 500 ≈ 1 et 2 ans.
DUREES_HORS_ECHANTILLON_D8 = (TAILLE_HORS_ECHANTILLON_PANNEAU, 250, 500)
# Minimum pour la synthèse D7 : les bougies réservées à D8, puis une fenêtre walk-forward (train + test du
# protocole utilisé, voir `protocole_panneau`). En dessous, walk_forward_backtest lève une ValueError.
# Valeur pour les fixtures (protocole court par défaut) ; sur un pack réel, voir `nb_min_bougies_synthese`.
NB_MIN_BOUGIES_SYNTHESE = TAILLE_HORS_ECHANTILLON_PANNEAU + TAILLE_TRAIN_DEFAUT + TAILLE_TEST_DEFAUT


def nb_min_bougies_synthese(taille_train: int, taille_test: int) -> int:
    """Bougies nécessaires à la synthèse D7 pour un protocole (train, test) donné."""
    return TAILLE_HORS_ECHANTILLON_PANNEAU + taille_train + taille_test

FIXTURES_PAR_INSTRUMENT = {
    "GOLD": "backtest/bougies_gold_300h.json",
    "ES": "backtest/bougies_es_300h.json",
}

LIBELLE_NIVEAU_RISQUE = {
    NiveauRisque.FAIBLE: "Faible",
    NiveauRisque.MODERE: "Modéré",
    NiveauRisque.ELEVE: "Élevé",
}

# Palette catégorielle validée (contraste et daltonisme) ; ordre fixe, une couleur par série.
SERIES_PRIX = {
    "close": ("Close", "#2a78d6"),
    "sma_20": ("SMA 20", "#eb6834"),
    "ema_20": ("EMA 20", "#1baf7a"),
}
COULEUR_CAPITAL = "#2a78d6"


def graphique_prix(df: pd.DataFrame) -> alt.Chart:
    """Prix et moyennes mobiles, axe vertical ajusté aux valeurs (un axe partant de 0 écrase la courbe)."""
    long = (
        df[list(SERIES_PRIX)]
        .rename(columns={col: libelle for col, (libelle, _) in SERIES_PRIX.items()})
        .rename_axis("Date")
        .reset_index()
        .melt(id_vars="Date", var_name="Série", value_name="Prix")
        .dropna()  # période de chauffe des moyennes : rien n'est tracé, rien n'est inventé
    )
    libelles = [libelle for libelle, _ in SERIES_PRIX.values()]
    couleurs = [couleur for _, couleur in SERIES_PRIX.values()]
    return (
        alt.Chart(long)
        .mark_line(strokeWidth=2)
        .encode(
            x=alt.X("Date:T", title=None, axis=alt.Axis(format="%m/%Y")),
            y=alt.Y("Prix:Q", title="Prix", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "Série:N",
                scale=alt.Scale(domain=libelles, range=couleurs),
                legend=alt.Legend(orient="bottom", title=None),
            ),
            tooltip=[
                alt.Tooltip("Date:T", format="%d/%m/%Y"),
                "Série:N",
                alt.Tooltip("Prix:Q", format=",.2f"),
            ],
        )
    )


def graphique_capital(points: list[tuple], titre_x: str) -> alt.Chart:
    """Courbe de capital datée ; axe vertical ajusté aux valeurs, un point par trade."""
    donnees = pd.DataFrame(points, columns=["Date", "Capital ($)"])
    return (
        alt.Chart(donnees)
        .mark_line(
            strokeWidth=2, color=COULEUR_CAPITAL, point=alt.OverlayMarkDef(size=60, color=COULEUR_CAPITAL)
        )
        .encode(
            x=alt.X("Date:T", title=titre_x, axis=alt.Axis(format="%d/%m/%Y", tickCount="day")),
            y=alt.Y("Capital ($):Q", scale=alt.Scale(zero=False)),
            tooltip=[
                alt.Tooltip("Date:T", format="%d/%m/%Y %H:%M"),
                alt.Tooltip("Capital ($):Q", format=",.2f"),
            ],
        )
    )


def charger_bougies(instrument_id: str) -> list[Bougie]:
    """Charge les fixtures synthétiques de démonstration de l'instrument (jamais le pack réel)."""
    chemin = Path(__file__).parent.parent / "fixtures" / FIXTURES_PAR_INSTRUMENT[instrument_id]
    with open(chemin) as f:
        donnees = json.load(f)
    return [Bougie(**d) for d in donnees]


def charger_bougies_pack(instrument_id: str) -> list[Bougie]:
    """Charge le pack gelé : le SHA-256 est vérifié AVANT tout calcul (ErreurIntegritePack sinon)."""
    return source_pack.charger_bougies_pack(instrument_id)  # source unique (DINIKA_PACK_DIR)


@st.cache_data(show_spinner="Calcul de la synthèse (D2, D3, D4)…", max_entries=32)
def _synthese_en_cache(
    instrument_id: str,
    cle_bougies: tuple,
    donnees_issues_du_pack: bool,
    capital_virtuel: float | None,
    fenetre_max_bougies: int | None,
    _bougies: list[Bougie],
) -> SynthesePanneauRisque:
    """Synthèse mise en cache : Streamlit réexécute tout le script à chaque action de l'utilisateur.

    `_bougies` (préfixe « _ ») n'est pas haché ; la clé du cache est `cle_bougies`, calculée par
    `dashboard.synthese.empreinte_bougies`, qui change dès qu'une bougie utilisée change.
    """
    return construire_synthese_panneau_risque(
        instrument_id,
        _bougies,
        donnees_issues_du_pack=donnees_issues_du_pack,
        capital_virtuel=capital_virtuel,
        fenetre_max_bougies=fenetre_max_bougies,
    )


def libelle_duree_d8(nb_bougies: int) -> str:
    """Libellé du réglage D8 : « 250 bougies (≈ 1 an) » (≈ 250 séances par an)."""
    annees = nb_bougies // 250
    if annees == 0:
        return f"{nb_bougies} bougies"
    return f"{nb_bougies} bougies (≈ {annees} an{'s' if annees > 1 else ''})"


# =============================================================================
# BLOC 1 -- LE panneau D7 (risque), au sens strict de l'offre technique.
# C'est CETTE fonction qu'on branchera dans le tableau de bord commun assemblé
# avec Harimamy (panneau marché) et Oly (panneau sentiment) -- appelable
# telle quelle, dans une colonne Streamlit ou tout autre conteneur.
# =============================================================================
def afficher_panneau_risque_quant(
    instrument_id: str,
    bougies: list[Bougie],
    donnees_issues_du_pack: bool = False,
    capital_virtuel: float | None = None,
    fenetre_max_bougies: int | None = None,
) -> None:
    """Affiche UNIQUEMENT le panneau risque/quant -- indicateurs, signal.

    actuel, validation walk-forward. Rien d'autre : le paper-trading et la
    vue portefeuille sont un travail commun, pas ce panneau individuel.

    Les calculs vivent dans dashboard/synthese.py (testé, critère < 3 s) ;
    cette fonction ne fait qu'afficher.
    """
    debut = time.perf_counter()
    synthese = _synthese_en_cache(
        instrument_id,
        empreinte_bougies(bougies, fenetre_max_bougies),
        donnees_issues_du_pack,
        capital_virtuel,
        fenetre_max_bougies,
        bougies,
    )
    duree_obtention = time.perf_counter() - debut
    if fenetre_max_bougies is not None:
        bougies = bougies[-fenetre_max_bougies:]
    signal = synthese.signal
    df = ajouter_indicateurs(bougies_vers_dataframe(bougies), instrument_id)

    # Bandeau permanent : EN HAUT du panneau (charte éthique), puis origine des données.
    st.warning(synthese.bandeau_avertissement)
    st.info(synthese.libelle_origine)
    st.caption(f"Bougies analysées : {synthese.nb_bougies_analysees}")

    # Alertes (D7, critère CDC : < 5 s) : signalent un état qui mérite l'attention immédiate,
    # au-delà des chiffres bruts affichés plus bas (drawdown élevé, taille nulle, etc.).
    alertes, duree_alertes = generer_alertes(synthese)
    afficheur = {
        NiveauAlerte.CRITIQUE: st.error,
        NiveauAlerte.AVERTISSEMENT: st.warning,
        NiveauAlerte.INFO: st.info,
    }
    for alerte in alertes:
        afficheur[alerte.niveau](alerte.message)
    st.caption(
        f"{len(alertes)} alerte(s) calculée(s) en {duree_alertes:.3f} s (critère CDC : < 5 s)"
    )

    st.subheader(f"Panneau Risque — {instrument_id}")

    col_graphiques, col_signal = st.columns([2, 1])
    with col_graphiques:
        st.caption("Prix et moyennes mobiles")
        st.altair_chart(graphique_prix(df), use_container_width=True)
        st.caption("RSI (14)")
        st.line_chart(df[["rsi_14"]])

    with col_signal:
        st.caption("Signal actuel (D2 + D4)")
        rsi, atr = signal.indicateurs.rsi_14, signal.indicateurs.atr_14
        st.metric("RSI-14", f"{rsi:.1f}" if rsi is not None else "N/A")
        st.metric("ATR-14", f"{atr:.2f}" if atr is not None else "N/A")
        st.metric("Stop-loss", signal.risque.stop_loss)
        st.metric("Take-profit", signal.risque.take_profit)
        st.metric("Taille de position", signal.risque.taille_position_recommandee)
        if synthese.explication_taille_nulle:
            st.caption("Voir l'alerte ci-dessus pour le détail du calcul.")
        # Champs du contrat « Signal quantitatif » v1.1 (D-030), calculés par le même moteur que l'API.
        entree = signal.signal_entree
        st.metric(
            "Signal d'entrée",
            "N/A" if entree is None else ("Oui" if entree else "Non"),
            help="Oui = le Close vient de repasser au-dessus de la SMA-20 sur la dernière bougie.",
        )
        evaluation = signal.evaluation_risque
        seuils = obtenir_config(instrument_id).signal
        st.metric(
            "Niveau de risque",
            LIBELLE_NIVEAU_RISQUE[signal.niveau_risque] if signal.niveau_risque is not None else "N/A",
            help=(
                None
                if evaluation is None
                else (
                    f"ATR-14 = {evaluation.atr_pourcentage:.2f} % du prix ; plus élevé que "
                    f"{evaluation.percentile_volatilite:.0%} des {evaluation.fenetre_seances} dernières "
                    f"séances. Faible sous le percentile {seuils.seuil_risque_faible:.0%}, élevé au-dessus "
                    f"du percentile {seuils.seuil_risque_eleve:.0%} (D-030)."
                )
            ),
        )

    st.caption(
        f"Validation walk-forward (D3) — sur la zone de validation uniquement, fenêtres train "
        f"{synthese.taille_train} / test {synthese.taille_test} bougies"
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Sharpe", synthese.sharpe if synthese.sharpe is not None else "N/A")
    c2.metric(
        "Drawdown max",
        f"{synthese.drawdown_max:.1%}" if synthese.drawdown_max is not None else "N/A",
        help=(
            "Chute maximale de la courbe de capital en dollars (taille en contrats entiers fixée par D4), "
            "en proportion du sommet précédent (D-009)."
        ),
    )
    c3.metric(
        "Taux de réussite",
        f"{synthese.taux_reussite:.0%}" if synthese.taux_reussite is not None else "N/A",
    )
    c4.metric("Nb trades", synthese.nb_trades)
    st.caption(
        f"Synthèse affichée en {duree_obtention:.2f} s (calcul initial : "
        f"{synthese.duree_calcul_secondes:.2f} s, puis mise en cache ; critère CDC : < 3 s)"
    )


def afficher_demo_paper_trading(
    instrument_id: str, bougies: list[Bougie], capital_virtuel: float, backtest_affiche: bool = True
) -> None:
    """Démonstration D8 : réglage de la période simulée, puis résultat de la simulation hors-échantillon.

    D8 rejoue tout l'historique chargé : il calibre k ATR sur la partie ancienne et ne simule que sur les
    N bougies les plus récentes. Une durée n'est proposée que si elle laisse au moins la moitié de la
    série pour la calibration ; si aucune ne convient, un message remplace la simulation.
    `backtest_affiche` : faux quand le panneau risque est remplacé par un message (historique trop court) ;
    la légende ne compare alors plus la période D8 à un backtest absent.
    """
    durees_possibles = [n for n in DUREES_HORS_ECHANTILLON_D8 if n <= len(bougies) // 2]
    if not durees_possibles:
        duree_min = DUREES_HORS_ECHANTILLON_D8[0]
        st.warning(
            f"Paper-trading D8 indisponible : {len(bougies)} bougies chargées, il en faut au moins "
            f"{2 * duree_min} pour simuler {duree_min} bougies tout en gardant une période de calibration "
            "au moins aussi longue."
        )
        return
    taille_hors_echantillon = st.select_slider(
        "Période simulée par D8 (bougies les plus récentes, hors-échantillon)",
        options=durees_possibles,
        value=durees_possibles[0],
        format_func=libelle_duree_d8,
    )
    resultat_pt = simuler_paper_trading_hors_echantillon(
        bougies,
        instrument_id,
        taille_hors_echantillon=taille_hors_echantillon,
        capital_initial=capital_virtuel,
    )
    debut_zone = resultat_pt.debut_zone_hors_echantillon
    if not backtest_affiche:
        comparaison = ""
    elif taille_hors_echantillon <= TAILLE_HORS_ECHANTILLON_PANNEAU:
        comparaison = "Ces données n'ont pas servi au backtest walk-forward affiché plus haut."
    else:
        comparaison = (
            f"Au-delà de {TAILLE_HORS_ECHANTILLON_PANNEAU} bougies, cette période recouvre en partie "
            "celle du backtest affiché plus haut "
            "(sans effet sur D8, qui n'utilise que sa propre calibration)."
        )
    st.caption(
        f"Zone hors-échantillon : du {debut_zone:%d/%m/%Y} au {bougies[-1].timestamp:%d/%m/%Y} ; "
        f"k ATR = {resultat_pt.multiplicateur_atr_utilise} calibré uniquement sur les bougies antérieures. "
        + comparaison
    )
    if resultat_pt.journal:
        debut_pt = min(t.entree_ts for t in resultat_pt.journal)
        points_pt = [(debut_pt, resultat_pt.capital_initial)] + [
            (t.sortie_ts, t.capital_apres) for t in resultat_pt.journal
        ]
        st.altair_chart(graphique_capital(points_pt, "Date de sortie des trades"), use_container_width=True)
        variation = resultat_pt.capital_final - resultat_pt.capital_initial
        st.metric("Capital final", f"${resultat_pt.capital_final:,.2f}", delta=f"{variation:+,.2f} $")
        st.dataframe(pd.DataFrame([t.model_dump() for t in resultat_pt.journal]))
    else:
        # Une courbe plate sur un seul point n'apprend rien : on dit explicitement ce qui s'est passé.
        st.info(
            f"Aucun trade complet sur les {taille_hors_echantillon} dernières bougies "
            "(zone hors-échantillon) : aucune entrée n'a été "
            "suivie d'une sortie par stop-loss ou take-profit sur cette période. Le capital virtuel reste à "
            f"{resultat_pt.capital_initial:,.0f} $. Ce résultat est normal sur une période courte ; il ne "
            "constitue ni un gain ni une perte."
        )


# =============================================================================
# BLOC 2 -- démonstration élargie (sélecteur, D8, vue portefeuille).
# PAS "ton panneau" au sens strict -- du travail commun (D7/D8, Sprint 3),
# affiché ici uniquement pour visualiser l'ensemble en attendant
# l'assemblage réel avec les 2 autres pistes.
# =============================================================================
st.set_page_config(page_title="DINIKA — Panneau Quant", layout="wide")
st.title("Piste Quantitative — démonstration (D2, D3, D4, D7, D8)")
st.caption(
    "La section 'Panneau Risque' ci-dessous est la fonction réutilisable prête pour "
    "l'assemblage final. Le reste (D8, portefeuille) est une démonstration du travail "
    "commun, pas le panneau individuel lui-même."
)

ids_reels = instruments_avec_donnees_reelles()
liste_instruments = list(INSTRUMENTS.keys())
instrument_id = st.selectbox(
    "Instrument", liste_instruments, index=liste_instruments.index(ids_reels[0]) if ids_reels else 0
)

# La source « pack réel » n'est proposée que pour un instrument réellement adossé à un pack gelé.
sources_possibles = (
    [SOURCE_PACK, SOURCE_FIXTURES]
    if INSTRUMENTS[instrument_id].origine_donnees is OrigineDonnees.REEL_GELE
    else [SOURCE_FIXTURES]
)
source = st.selectbox("Source des données", sources_possibles)
# Valeur proposée = capital de l'instrument selon D-012 (2 000 000 $ pour ES) ; l'utilisateur peut la changer,
# et un « 0 contrat » est alors expliqué avec les chiffres.
capital_virtuel = st.number_input(
    "Capital virtuel ($)",
    min_value=1_000.0,
    value=resoudre_capital_virtuel(instrument_id),
    step=1_000.0,
    format="%.0f",
)

utilise_le_pack = source == SOURCE_PACK
bougies = charger_bougies_pack(instrument_id) if utilise_le_pack else charger_bougies(instrument_id)
fenetre = FENETRE_PANNEAU_PACK if utilise_le_pack else None

nb_bougies_synthese = len(bougies[-fenetre:] if fenetre else bougies)
train_panneau, test_panneau = protocole_panneau(instrument_id, utilise_le_pack)
nb_min_synthese = nb_min_bougies_synthese(train_panneau, test_panneau)
synthese_affichee = nb_bougies_synthese >= nb_min_synthese
if not synthese_affichee:
    # Sans ce contrôle, walk_forward_backtest lève une ValueError et toute la page plante.
    st.warning(BANDEAU_AVERTISSEMENT)  # bandeau permanent (CDC), normalement affiché par le panneau
    st.error(
        f"Historique trop court pour le panneau risque de {instrument_id} : {nb_bougies_synthese} "
        f"bougies chargées, il en faut au moins {nb_min_synthese} "
        f"({TAILLE_HORS_ECHANTILLON_PANNEAU} réservées au paper-trading D8, puis "
        f"{train_panneau + test_panneau} pour une fenêtre walk-forward de "
        f"{train_panneau} + {test_panneau}). Aucun résultat n'est calculé sur un historique "
        "aussi court."
    )
else:
    afficher_panneau_risque_quant(
        instrument_id,
        bougies,
        donnees_issues_du_pack=utilise_le_pack,
        capital_virtuel=capital_virtuel,
        fenetre_max_bougies=fenetre,
    )

st.divider()
st.subheader("Démonstration — Paper-trading (D8, travail commun)")
afficher_demo_paper_trading(instrument_id, bougies, capital_virtuel, backtest_affiche=synthese_affichee)

st.divider()
st.subheader("Démonstration — Vue portefeuille (D4/D7, travail commun)")
st.caption(
    "Répond au §6 du registre des risques de l'audit : "
    "plafonner l'exposition totale, pas juste par trade. "
    "Cette vue utilise toujours les fixtures SYNTHÉTIQUES de tous les instruments."
)

plafond_ratio = st.slider("Plafond d'exposition (multiple du capital)", 0.5, 10.0, 3.0, step=0.5)
bougies_tous_instruments = {iid: charger_bougies(iid) for iid in INSTRUMENTS}
resultat_portefeuille = simuler_portefeuille(
    bougies_tous_instruments,
    capital_initial=capital_virtuel,  # capital saisi plus haut dans la page : aucune valeur cachée
    plafond_exposition_ratio=plafond_ratio,
)

cp1, cp2, cp3 = st.columns(3)
cp1.metric("Capital final (portefeuille)", f"${resultat_portefeuille.capital_final:,.2f}")
cp2.metric("Trades exécutés", len(resultat_portefeuille.trades))
cp3.metric("Trades rejetés (plafond)", len(resultat_portefeuille.trades_rejetes))

if resultat_portefeuille.trades:
    # courbe_capital[0] = capital de départ, puis un point par trade fermé, dans l'ordre chronologique.
    debut_portefeuille = min(t.entree_ts for t in resultat_portefeuille.trades)
    points_capital = [(debut_portefeuille, resultat_portefeuille.capital_initial)] + [
        (t.sortie_ts, t.capital_apres) for t in resultat_portefeuille.trades
    ]
    st.altair_chart(
        graphique_capital(points_capital, "Date de sortie des trades"), use_container_width=True
    )

if resultat_portefeuille.trades_rejetes:
    st.caption("Trades refusés car ils auraient dépassé le plafond d'exposition :")
    st.dataframe(pd.DataFrame([r.model_dump() for r in resultat_portefeuille.trades_rejetes]))
