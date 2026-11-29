// Plan de l'espace Trader : six rubriques dans la barre latérale.
// Chaque page garde son identifiant dans l'adresse (#tableau, #risque…) : un lien ou un rechargement y revient.
// `aide` : une phrase simple, affichée sous le titre, qui dit au trader ce qu'il trouvera sur la page.

// Ordre de la barre : la piste quantitative d'abord, puis D7, D8, le flux Data, l'historique et le profil.
export const RUBRIQUES = [
  {
    id: "quant",
    libelle: "Piste QUANTITATIF",
    code: "D2, D3, D4",
    icone: "quant",
    pages: ["indicateurs", "backtest", "ml", "risque"],
  },
  {
    id: "tableau",
    libelle: "Tableau de bord",
    code: "D7",
    icone: "tableau",
    pages: ["tableau"],
    aide: "Votre point du jour : le prix, le risque si vous entrez, et la décision proposée.",
  },
  {
    id: "simulation",
    libelle: "Paper Trading",
    code: "D8",
    icone: "simulation",
    pages: ["simulation"],
    aide: "Entraînez-vous sans argent réel : chaque décision est simulée et notée dans le journal.",
  },
  {
    id: "flux",
    libelle: "Flux temps réel",
    code: "Data",
    icone: "flux",
    pages: ["flux"],
    aide: "Suivez le marché seconde par seconde, sans effet sur la décision du jour.",
  },
  {
    id: "historique",
    libelle: "Historique",
    code: "",
    icone: "historique",
    pages: ["historique"],
    aide: "Retrouvez vos backtests, signaux et simulations enregistrés.",
  },
  {
    id: "profil",
    libelle: "Profil",
    code: "",
    icone: "profil",
    pages: ["profil"],
    aide: "Vos préférences et les règles de risque qui protègent votre capital.",
  },
];

// Sous-pages de la piste quantitative : ce que fait chaque dimension, en une phrase et quelques fonctionnalités.
// Les nombres viennent de la configuration du moteur (GET /instruments), jamais recopiés ici.
export const PAGES_QUANT = [
  {
    id: "indicateurs",
    code: "D2",
    libelle: "Indicateurs techniques",
    role: "Transformer les prix en indicateurs de tendance, de dynamique et de volatilité, puis en signal d'entrée.",
    fonctions: () => [
      "Tendance : SMA 20 et EMA 20",
      "Dynamique : RSI 14, MACD et sa ligne de signal",
      "Volatilité : ATR 14, utilisé par D4 pour le stop",
      "Signal : la clôture passe au-dessus de la SMA 20",
    ],
  },
  {
    id: "backtest",
    code: "D3",
    libelle: "Backtest walk-forward",
    role: "Vérifier, sur des périodes jamais vues lors du réglage, que la règle mérite confiance avant de l'utiliser.",
    fonctions: (c) => [
      `Fenêtres glissantes : ${c.taille_train_reference} bougies de réglage (TRAIN), ${c.taille_test_reference} de test (TEST)`,
      "Distance du stop apprise sur chaque TRAIN",
      "Mesures sur TEST uniquement : trades, taux de réussite, Sharpe, drawdown",
      "Comparaison de trois protocoles",
      "Filtre d'apprentissage évalué à la demande",
    ],
  },
  {
    id: "risque",
    code: "D4",
    libelle: "Gestion du risque",
    role: "Décider combien de contrats prendre et où sortir, sans jamais dépasser la perte autorisée.",
    fonctions: (c) => [
      `Risque maximal : ${pourcent(c.pourcentage_risque_par_trade)} du capital par trade`,
      `Stop-loss à ${nombreFr(c.multiplicateur_atr_stop)} × ATR, take-profit à ${nombreFr(c.ratio_risque_gain)} × la distance du stop`,
      "Taille en contrats entiers, arrondie vers le bas",
      "Position refusée si un seul contrat dépasse la perte autorisée",
    ],
  },
];

const nombreFr = (v) => (v == null ? "—" : String(v).replace(".", ","));
const pourcent = (v) => (v == null ? "—" : `${nombreFr(Math.round(v * 10000) / 100)} %`);

export const TOUTES_LES_PAGES = RUBRIQUES.flatMap((r) => r.pages);

// « ml » : ancienne adresse du filtre d'apprentissage, désormais ouvert dans la page D3.
export const pageQuantAffichee = (page) => (page === "ml" ? "backtest" : page);

export function rubriqueDe(page) {
  return RUBRIQUES.find((r) => r.pages.includes(page)) ?? RUBRIQUES[0];
}

export function libellePage(page) {
  const quant = PAGES_QUANT.find((p) => p.id === pageQuantAffichee(page));
  if (quant) return `${quant.code} · ${quant.libelle}`;
  const r = rubriqueDe(page);
  return r.code && r.code !== "PostgreSQL" && r.code !== "Data" ? `${r.libelle} (${r.code})` : r.libelle;
}

export function aidePage(page) {
  const quant = PAGES_QUANT.find((p) => p.id === pageQuantAffichee(page));
  return quant ? `Piste quantitative — ${quant.role}` : rubriqueDe(page).aide;
}

// Rappel permanent exigé par D7 (offre technique) : discret, en bas de la barre latérale.
export const BANDEAU = "Simulation uniquement · aucun ordre réel · aucune promesse de gain";
