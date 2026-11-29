import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { NON_DISPONIBLE, nombre, pourcentage } from "../format";
import { useDonnees } from "../useDonnees";
import { Chargement, Erreur } from "./Etat";

const LIBELLE_MODELE = {
  regle_seule: "Règle seule",
  regression_logistique: "Règle + régression logistique",
  gradient_boosting: "Règle + gradient boosting",
};

// Filtre d'apprentissage automatique (D-043) : comparaison walk-forward avec la règle seule.
export default function ModeleML({ instrument }) {
  const evaluation = useDonnees(() => api.evaluationMl(instrument), [instrument]);
  if (evaluation.chargement) return <Chargement texte="Évaluation walk-forward des modèles (environ 15 s)…" />;
  if (evaluation.erreur) return <Erreur erreur={evaluation.erreur} />;
  const lignes = evaluation.donnees.map((l) => ({ ...l, libelle: LIBELLE_MODELE[l.modele] ?? l.modele }));
  const modeles = lignes.filter((l) => l.auc !== null);

  return (
    <section aria-label="Modèle d'apprentissage">
      <h2>Modèle d'apprentissage : filtre des signaux</h2>
      <p className="note">
        Chaque modèle apprend, avant chaque fenêtre de test, sur les seuls signaux dont l'issue était déjà connue, puis
        ne garde que les signaux jugés gagnants. Même protocole, mêmes coûts et même gestion du risque que la règle seule.
      </p>
      <table>
        <thead>
          <tr>
            <th>Variante</th>
            <th>AUC</th>
            <th>Gagnants parmi les signaux gardés</th>
            <th>Trades</th>
            <th>Taux de réussite</th>
            <th>Sharpe</th>
            <th>Drawdown max</th>
          </tr>
        </thead>
        <tbody>
          {lignes.map((l) => (
            <tr key={l.modele}>
              <td>{l.libelle}</td>
              <td>{l.auc === null ? "—" : nombre(l.auc, 3)}</td>
              <td>
                {l.part_gagnants_conserves === null
                  ? "—"
                  : `${pourcentage(l.part_gagnants_conserves)} (tous : ${pourcentage(l.part_gagnants_tous)})`}
              </td>
              <td>{l.nb_trades}</td>
              <td>{pourcentage(l.taux_reussite)}</td>
              <td>{nombre(l.sharpe, 3)}</td>
              <td>{pourcentage(l.drawdown_max)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>AUC des modèles (0,5 = hasard)</h3>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={modeles} layout="vertical" margin={{ left: 80 }}>
          <CartesianGrid stroke="var(--grille)" horizontal={false} />
          <XAxis type="number" domain={[0, 1]} />
          <YAxis type="category" dataKey="libelle" width={200} />
          <Tooltip formatter={(v) => (v === null ? NON_DISPONIBLE : nombre(v, 3))} />
          <ReferenceLine x={0.5} stroke="var(--critique)" strokeDasharray="4 3" />
          <Bar isAnimationActive={false} dataKey="auc" name="AUC" fill="var(--serie-1)" />
        </BarChart>
      </ResponsiveContainer>
      <p className="note">
        Une AUC inférieure ou égale à 0,5 signifie que le modèle ne reconnaît pas les signaux gagnants : un écart de Sharpe
        vient alors du chemin différent des trades, pas d'une capacité de prédiction.
      </p>
    </section>
  );
}
