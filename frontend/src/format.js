// Mise en forme des valeurs. Règle du contrat (IA13) : une valeur null signifie « non calculable » ;
// elle s'affiche « non disponible », jamais 0.
export const NON_DISPONIBLE = "non disponible";

const estAbsente = (valeur) => valeur === null || valeur === undefined || Number.isNaN(valeur);

export function nombre(valeur, decimales = 2) {
  if (estAbsente(valeur)) return NON_DISPONIBLE;
  return valeur.toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
}

export function pourcentage(ratio, decimales = 1) {
  if (estAbsente(ratio)) return NON_DISPONIBLE;
  return `${nombre(ratio * 100, decimales)} %`;
}

export function dollars(valeur) {
  if (estAbsente(valeur)) return NON_DISPONIBLE;
  return `${nombre(valeur, 0)} $`;
}

export function date(texte) {
  if (!texte) return NON_DISPONIBLE;
  return new Date(texte).toLocaleDateString("fr-FR", { timeZone: "UTC" });
}

export function dateHeure(texte) {
  if (!texte) return NON_DISPONIBLE;
  return new Date(texte).toLocaleString("fr-FR", { timeZone: "UTC" }) + " UTC";
}

// Quand l'ATR est indisponible, la taille vaut 0 et stop = take-profit = prix : ce ne sont pas des niveaux.
export function niveauxDisponibles(signal) {
  return signal?.indicateurs?.atr_14 !== null && signal?.risque?.taille_position_recommandee > 0;
}

export const LIBELLE_NIVEAU = { faible: "faible", modere: "modéré", eleve: "élevé" };

// Signal fusionné v1.0.0 (Piste IA) et journal D8.
export const LIBELLE_DECISION = { entrer: "Entrer", attendre: "Attendre" };
export const LIBELLE_MODE = { complet: "fusion complète", technique_seule: "IA indisponible : technique seule" };
export const LIBELLE_CONVICTION = { forte: "forte", moderee: "modérée", faible: "faible" };
export const LIBELLE_EFFET = {
  confirme: "confirme",
  affaiblit: "affaiblit",
  suspend: "suspend",
  neutre: "neutre",
  non_disponible: "non disponible",
};
export const LIBELLE_EVENEMENT = { decision: "Décision", ordre_ignore: "Ordre ignoré", entree: "Entrée", sortie: "Sortie" };
const LIBELLE_MOTIF = {
  stop: "Stop-loss",
  stop_gap: "Stop-loss (gap)",
  take_profit: "Take-profit",
  position_deja_ouverte: "position déjà ouverte",
  ordre_deja_en_attente: "ordre déjà en attente",
  atr_indisponible: "ATR indisponible",
  coupe_circuit_perte_globale: "coupe-circuit de perte globale",
  taille_nulle: "taille nulle",
  plafond_exposition_portefeuille: "plafond d'exposition du portefeuille",
};

export function motif(code) {
  return LIBELLE_MOTIF[code] ?? code;
}
