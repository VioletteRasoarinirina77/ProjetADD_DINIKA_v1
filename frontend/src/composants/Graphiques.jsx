import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { nombre } from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Erreur } from "./Etat";

const HORIZON = 250;
const COULEURS = { prix: "var(--serie-1)", sma: "var(--serie-2)", ema: "var(--serie-3)", rsi: "var(--serie-4)" };

// Indicateurs D2 : prix avec SMA-20 et EMA-20, puis RSI-14, sur les 250 dernières séances.
export default function Graphiques({ instrument }) {
  const bougies = useDonnees(() => api.bougies(instrument, HORIZON), [instrument]);
  const indicateurs = useDonnees(() => api.indicateurs(instrument, HORIZON), [instrument]);

  if (bougies.chargement || indicateurs.chargement) return <Chargement texte="Chargement des séries…" />;
  if (bougies.erreur || indicateurs.erreur) return <Erreur erreur={bougies.erreur ?? indicateurs.erreur} />;

  const parDate = new Map(indicateurs.donnees.map((i) => [i.timestamp, i]));
  const points = bougies.donnees.map((b) => {
    const i = parDate.get(b.timestamp) ?? {};
    return { date: b.timestamp.slice(0, 10), prix: b.close, sma: i.sma_20, ema: i.ema_20, rsi: i.rsi_14 };
  });

  const dernier = points[points.length - 1] ?? {};

  return (
    <section aria-label="Indicateurs">
      <h2>Valeurs de la dernière séance</h2>
            <div className="grille">
        <Carte titre="Clôture" valeur={nombre(dernier.prix)} detail={dernier.date} />
        <Carte
          titre="SMA-20"
          valeur={nombre(dernier.sma)}
          detail={dernier.prix > dernier.sma ? "clôture au-dessus de la moyenne" : "clôture sous la moyenne"}
        />
        <Carte titre="EMA-20" valeur={nombre(dernier.ema)} />
        <Carte titre="RSI-14" valeur={nombre(dernier.rsi, 1)} detail="repères : 30 et 70" />
      </div>
      <p className="note">
        Le moteur entre quand la clôture repasse au-dessus de la SMA-20. Le RSI et l'EMA sont affichés pour l'analyse et servent
        au modèle d'apprentissage ; ils ne déclenchent pas d'entrée.
      </p>
      <h2>Prix et moyennes mobiles ({HORIZON} dernières séances)</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={points}>
          <CartesianGrid stroke="var(--grille)" vertical={false} />
          <XAxis dataKey="date" minTickGap={40} />
          <YAxis domain={["auto", "auto"]} width={70} />
          <Tooltip />
          <Legend />
          <Line isAnimationActive={false} dataKey="prix" name="Clôture" stroke={COULEURS.prix} dot={false} strokeWidth={2} />
          <Line isAnimationActive={false} dataKey="sma" name="SMA-20" stroke={COULEURS.sma} dot={false} strokeDasharray="5 3" />
          <Line isAnimationActive={false} dataKey="ema" name="EMA-20" stroke={COULEURS.ema} dot={false} />
        </LineChart>
      </ResponsiveContainer>
      <h2>RSI-14</h2>
      <ResponsiveContainer width="100%" height={180}>
        <LineChart data={points}>
          <CartesianGrid stroke="var(--grille)" vertical={false} />
          <XAxis dataKey="date" minTickGap={40} />
          <YAxis domain={[0, 100]} width={70} />
          <Tooltip />
          <ReferenceLine y={70} stroke="var(--discret)" strokeDasharray="3 3" />
          <ReferenceLine y={30} stroke="var(--discret)" strokeDasharray="3 3" />
          <Line isAnimationActive={false} dataKey="rsi" name="RSI-14" stroke={COULEURS.rsi} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </section>
  );
}
