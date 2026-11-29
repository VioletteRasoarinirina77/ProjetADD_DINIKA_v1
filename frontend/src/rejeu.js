// Logique du rejeu de campagne D8 : ce qui est connu à la bougie `index`, sans jamais regarder au-delà.
const jour = (horodatage) => horodatage.slice(0, 10);
const PAS_GRADUATION = 50;

export function etatRejeu(bougies, journal, capitalInitial, index) {
  const courant = jour(bougies[index].timestamp);
  const clos = journal.filter((t) => jour(t.sortie_ts) <= courant);
  const ouvert = journal.find((t) => jour(t.entree_ts) <= courant && jour(t.sortie_ts) > courant) ?? null;
  const evenements = [];
  for (const trade of journal) {
    if (jour(trade.entree_ts) <= courant) {
      evenements.push({ date: jour(trade.entree_ts), type: "entree", prix: trade.prix_entree, trade });
    }
    if (jour(trade.sortie_ts) <= courant) {
      evenements.push({ date: jour(trade.sortie_ts), type: "sortie", prix: trade.prix_sortie, trade });
    }
  }
  return {
    date: courant,
    cloture: bougies[index].close,
    capital: clos.length ? clos[clos.length - 1].capital_apres : capitalInitial,
    tradesClos: clos.length,
    ouvert,
    evenements,
  };
}

// Graduations fixes de l'axe des prix : l'échelle ne doit pas bouger pendant la lecture.
export function bornesPrix(bougies, journal) {
  const prix = [
    ...bougies.map((b) => b.close),
    ...journal.flatMap((t) => [t.stop_loss, t.take_profit]).filter((p) => p !== null && p !== undefined),
  ];
  const pas = Math.ceil((Math.max(...prix) - Math.min(...prix)) / 4 / PAS_GRADUATION) * PAS_GRADUATION;
  const debut = Math.floor(Math.min(...prix) / pas) * pas;
  const fin = Math.ceil(Math.max(...prix) / pas) * pas;
  return Array.from({ length: Math.round((fin - debut) / pas) + 1 }, (_, i) => debut + i * pas);
}
