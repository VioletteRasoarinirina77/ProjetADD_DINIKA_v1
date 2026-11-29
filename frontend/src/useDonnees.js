import { useCallback, useEffect, useState } from "react";

// Charge une donnée de l'API et expose { donnees, erreur, chargement, recharger }.
// `chargement` ne vaut vrai qu'au premier appel : une actualisation garde l'affichage en place, sans clignotement.
// `intervalleMs` : actualisation automatique. En cas d'échec, la dernière donnée reçue reste disponible.
export function useDonnees(charger, dependances, intervalleMs = null) {
  const [etat, setEtat] = useState({ donnees: null, erreur: null, chargement: true });

  const recharger = useCallback(() => {
    return charger()
      .then((donnees) => setEtat({ donnees, erreur: null, chargement: false }))
      .catch((erreur) => setEtat((precedent) => ({ ...precedent, erreur, chargement: false })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependances);

  useEffect(() => {
    recharger();
    if (!intervalleMs) return undefined;
    const minuteur = setInterval(recharger, intervalleMs);
    return () => clearInterval(minuteur);
  }, [recharger, intervalleMs]);

  return { ...etat, recharger };
}
