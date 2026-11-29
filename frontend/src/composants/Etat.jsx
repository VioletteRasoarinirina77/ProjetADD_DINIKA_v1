// Affichages communs : chargement, erreur, carte de valeur, pastille d'état, courbe simple.
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { nombre } from "../format";

export function Chargement({ texte = "Calcul en cours…" }) {
  return (
    <p className="etat" role="status">
      {texte}
    </p>
  );
}

export function Erreur({ erreur }) {
  if (!erreur) return null;
  return (
    <p className="alerte critique" role="alert">
      {erreur.message}
    </p>
  );
}

export function Carte({ titre, valeur, detail }) {
  return (
    <div className="carte">
      <span className="carte-titre">{titre}</span>
      <strong className="carte-valeur">{valeur}</strong>
      {detail && <span className="carte-detail">{detail}</span>}
    </div>
  );
}

// `ton` : ok, attention, neutre. Le texte porte toujours le sens : la couleur ne fait que le renforcer.
export function Pastille({ ton = "neutre", children }) {
  return <span className={`pastille ${ton}`}>{children}</span>;
}

export function Courbe({ points, x, y, nom, hauteur = 220 }) {
  return (
    <ResponsiveContainer width="100%" height={hauteur}>
      <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="var(--grille)" vertical={false} />
        <XAxis dataKey={x} minTickGap={48} tick={{ fill: "var(--discret)", fontSize: 12 }} stroke="var(--bord)" />
        <YAxis
          domain={["auto", "auto"]}
          width={84}
          tick={{ fill: "var(--discret)", fontSize: 12 }}
          stroke="var(--bord)"
          tickFormatter={(v) => nombre(v, 0)}
        />
        <Tooltip formatter={(v) => nombre(v)} contentStyle={{ background: "var(--surface)", borderColor: "var(--bord)" }} />
        <Line isAnimationActive={false} dataKey={y} name={nom} stroke="var(--accent)" strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
