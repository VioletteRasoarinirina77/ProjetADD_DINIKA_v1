const NB_LIGNES = 4;
const LARGEUR = 640;
const HAUTEUR_LIGNE = 26;
const MARGE_GAUCHE = 76;

// Schéma du walk-forward : la fenêtre glisse de la taille du TEST, le TEST d'une fenêtre n'a jamais servi à calibrer.
export default function SchemaWalkForward({ tailleTrain, tailleTest }) {
  const train = Math.max(Number(tailleTrain) || 1, 1);
  const test = Math.max(Number(tailleTest) || 1, 1);
  const total = train + test * NB_LIGNES;
  const echelle = (LARGEUR - MARGE_GAUCHE - 8) / total;
  const hauteur = NB_LIGNES * HAUTEUR_LIGNE + 30;

  return (
    <figure className="schema">
      <svg
        viewBox={`0 0 ${LARGEUR} ${hauteur}`}
        role="img"
        aria-label={`Walk-forward : apprentissage sur ${train} bougies, puis test sur les ${test} suivantes, et la fenêtre glisse`}
      >
        {Array.from({ length: NB_LIGNES }, (_, i) => {
          const debut = MARGE_GAUCHE + i * test * echelle;
          const y = i * HAUTEUR_LIGNE;
          return (
            <g key={i}>
              <text x="0" y={y + 15} className="schema-texte">
                Fenêtre {i + 1}
              </text>
              <rect x={debut} y={y + 2} width={train * echelle - 2} height={18} rx="3" className="schema-train" />
              <rect x={debut + train * echelle} y={y + 2} width={test * echelle - 2} height={18} rx="3" className="schema-test" />
            </g>
          );
        })}
        <text x={MARGE_GAUCHE} y={hauteur - 6} className="schema-texte">
          Temps →
        </text>
      </svg>
      <figcaption className="legende">
        <span className="point train" /> TRAIN {train} bougies : choix du stop <span className="point test" /> TEST {test}{" "}
        bougies : seul résultat compté
      </figcaption>
    </figure>
  );
}
