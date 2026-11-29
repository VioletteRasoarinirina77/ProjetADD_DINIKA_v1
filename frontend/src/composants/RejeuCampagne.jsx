import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { bornesPrix, etatRejeu } from "../rejeu";
import { date, dollars, motif, nombre } from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Erreur, Pastille } from "./Etat";

const VITESSES = [
  { libelle: "Lente", ms: 300 },
  { libelle: "Normale", ms: 120 },
  { libelle: "Rapide", ms: 40 },
];

function Graphique({ points, etat, bornes }) {
  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={points} margin={{ top: 12, right: 72, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="var(--grille)" vertical={false} />
        <XAxis dataKey="date" minTickGap={56} tick={{ fill: "var(--discret)", fontSize: 12 }} stroke="var(--bord)" />
        <YAxis
          domain={[bornes[0], bornes[bornes.length - 1]]}
          ticks={bornes}
          width={72}
          tick={{ fill: "var(--discret)", fontSize: 12 }}
          stroke="var(--bord)"
          tickFormatter={(v) => nombre(v, 0)}
        />
        <Tooltip formatter={(v) => nombre(v)} contentStyle={{ background: "var(--surface)", borderColor: "var(--bord)" }} />
        {etat.ouvert?.stop_loss && (
          <ReferenceLine
            y={etat.ouvert.stop_loss}
            stroke="var(--critique)"
            strokeDasharray="5 3"
            label={{ value: "Stop", position: "right", fill: "var(--critique)", fontSize: 12 }}
          />
        )}
        {etat.ouvert?.take_profit && (
          <ReferenceLine
            y={etat.ouvert.take_profit}
            stroke="var(--ok)"
            strokeDasharray="5 3"
            label={{ value: "Objectif", position: "right", fill: "var(--ok)", fontSize: 12 }}
          />
        )}
        <Line
          isAnimationActive={false}
          dataKey="visible"
          name="Clôture"
          stroke="var(--serie-1)"
          strokeWidth={2}
          dot={false}
          connectNulls={false}
        />
        <ReferenceDot x={etat.date} y={etat.cloture} r={4} fill="var(--serie-1)" stroke="var(--surface)" strokeWidth={2} />
        {etat.evenements.map((e) => (
          <ReferenceDot
            key={`${e.type}-${e.date}`}
            x={e.date}
            y={e.prix}
            r={6}
            fill={e.type === "entree" ? "var(--serie-3)" : "var(--serie-2)"}
            stroke="var(--surface)"
            strokeWidth={2}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

// Rejeu de la campagne D8, bougie par bougie : les trades sont ceux calculés par le moteur, seul l'affichage avance.
export default function RejeuCampagne({ instrument, campagne }) {
  const taille = campagne.taille_hors_echantillon;
  const bougies = useDonnees(() => api.bougies(instrument, taille), [instrument, taille]);
  const [index, setIndex] = useState(0);
  const [lecture, setLecture] = useState(false);
  const [vitesse, setVitesse] = useState(VITESSES[1].ms);
  const serie = useMemo(() => bougies.donnees ?? [], [bougies.donnees]);
  const dernier = serie.length - 1;

  useEffect(() => {
    if (!lecture) return undefined;
    const minuteur = setInterval(() => setIndex((i) => Math.min(i + 1, dernier)), vitesse);
    return () => clearInterval(minuteur);
  }, [lecture, vitesse, dernier]);

  useEffect(() => {
    if (index >= dernier) setLecture(false);
  }, [index, dernier]);

  const points = useMemo(
    () => serie.map((b, i) => ({ date: b.timestamp.slice(0, 10), visible: i <= index ? b.close : null })),
    [serie, index],
  );
  const bornes = useMemo(
    () => (serie.length ? bornesPrix(serie, campagne.journal) : [0, 1]),
    [serie, campagne.journal],
  );

  if (bougies.chargement) return <Chargement texte="Préparation du rejeu…" />;
  if (!serie.length) return <Erreur erreur={bougies.erreur} />;
  const etat = etatRejeu(serie, campagne.journal, campagne.capital_initial, index);
  const recents = etat.evenements.slice().reverse().slice(0, 6);

  return (
    <div className="panneau rejeu" aria-label="Rejeu de la campagne">
      <div className="titre-section">
        <h3>Rejeu bougie par bougie</h3>
        <span className="legende">
          <span className="point entree" /> Entrée <span className="point sortie" /> Sortie
        </span>
      </div>
      <div className="grille serree">
        <Carte titre="Séance" valeur={date(serie[index].timestamp)} detail={`bougie ${index + 1} sur ${serie.length}`} />
        <Carte titre="Clôture" valeur={nombre(etat.cloture)} />
        <Carte titre="Capital virtuel" valeur={dollars(etat.capital)} />
        <Carte titre="Trades clôturés" valeur={`${etat.tradesClos} sur ${campagne.nb_trades}`} />
        <Carte titre="Position" valeur={etat.ouvert ? `${etat.ouvert.taille_position} contrat(s)` : "Aucune"} />
      </div>
      <Graphique points={points} etat={etat} bornes={bornes} />
      <div className="commandes">
        <button onClick={() => setLecture(!lecture)} disabled={index >= dernier}>
          {lecture ? "Pause" : "Lecture"}
        </button>
        <button className="secondaire" onClick={() => setIndex(Math.min(index + 1, dernier))} disabled={lecture || index >= dernier}>
          Bougie suivante
        </button>
        <button
          className="secondaire"
          onClick={() => {
            setLecture(false);
            setIndex(0);
          }}
        >
          Recommencer
        </button>
        <label className="ligne">
          Vitesse
          <select value={vitesse} onChange={(e) => setVitesse(Number(e.target.value))}>
            {VITESSES.map((v) => (
              <option key={v.ms} value={v.ms}>
                {v.libelle}
              </option>
            ))}
          </select>
        </label>
        <input
          className="curseur"
          type="range"
          aria-label="Position dans le rejeu"
          min="0"
          max={dernier}
          value={index}
          onChange={(e) => {
            setLecture(false);
            setIndex(Number(e.target.value));
          }}
        />
      </div>
      {recents.length === 0 && <p className="note">Aucun trade pour l'instant : le moteur attend un croisement haussier.</p>}
      {recents.length > 0 && (
        <ul className="evenements">
          {recents.map((e) => (
            <li key={`${e.type}-${e.date}`}>
              <Pastille ton={e.type === "entree" ? "ok" : "neutre"}>{e.type === "entree" ? "Entrée" : "Sortie"}</Pastille>
              <span>
                {date(e.date)} :{" "}
                {e.type === "entree"
                  ? `${e.trade.taille_position} contrat(s) à ${nombre(e.prix)}, stop ${nombre(e.trade.stop_loss)}, objectif ${nombre(e.trade.take_profit)}`
                  : `${motif(e.trade.motif_sortie)} à ${nombre(e.prix)}, résultat ${dollars(e.trade.pnl_dollars)}`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
