import { useEffect, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { NON_DISPONIBLE, dateHeure, nombre } from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Erreur, Pastille } from "./Etat";

// Flux temps réel de la Piste DATA (D-051). Toutes les valeurs viennent du moteur (GET /flux/{id}/etat) :
// l'interface n'en calcule aucune. Les indicateurs servent à la surveillance : aucune décision, aucun ordre.
const INTERVALLE_MS = 1000;

const STATUT = {
  connecte: ["ok", "Connecté au flux Data"],
  connexion: ["neutre", "Connexion en cours…"],
  silence: ["attention", "Silence du flux : signaux suspendus"],
  deconnecte: ["attention", "Déconnecté : nouvelle tentative automatique"],
  arrete: ["neutre", "Écoute arrêtée"],
};

const LIBELLE_JOURNAL = {
  connexion: "Connexion",
  instantane: "Instantané",
  revision: "Révision",
  alerte: "Alerte",
  erreur: "Erreur",
  coupure: "Coupure",
  arret: "Arrêt",
};

const heure = (texte) => (texte ? texte.slice(11, 19) : "");

function GraphiquePrix({ points }) {
  const donnees = points.map((p) => ({ heure: heure(p.timestamp), close: p.close, sma: p.sma_20, ema: p.ema_20 }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={donnees} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="var(--grille)" vertical={false} />
        <XAxis dataKey="heure" minTickGap={64} tick={{ fill: "var(--discret)", fontSize: 12 }} stroke="var(--bord)" />
        <YAxis
          domain={["auto", "auto"]}
          width={84}
          tick={{ fill: "var(--discret)", fontSize: 12 }}
          stroke="var(--bord)"
          tickFormatter={(v) => nombre(v, 2)}
        />
        <Tooltip formatter={(v) => nombre(v)} contentStyle={{ background: "var(--surface)", borderColor: "var(--bord)" }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Line isAnimationActive={false} dataKey="close" name="Clôture" stroke="var(--serie-1)" strokeWidth={2} dot={false} />
        <Line isAnimationActive={false} dataKey="sma" name="SMA 20" stroke="var(--serie-2)" strokeWidth={1.5} dot={false} />
        <Line isAnimationActive={false} dataKey="ema" name="EMA 20" stroke="var(--serie-3)" strokeWidth={1.5} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

function GraphiqueRsi({ points }) {
  const donnees = points.map((p) => ({ heure: heure(p.timestamp), rsi: p.rsi_14 }));
  return (
    <ResponsiveContainer width="100%" height={140}>
      <LineChart data={donnees} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="var(--grille)" vertical={false} />
        <XAxis dataKey="heure" minTickGap={64} tick={{ fill: "var(--discret)", fontSize: 12 }} stroke="var(--bord)" />
        <YAxis domain={[0, 100]} ticks={[30, 50, 70]} width={84} tick={{ fill: "var(--discret)", fontSize: 12 }} stroke="var(--bord)" />
        <ReferenceLine y={70} stroke="var(--bord)" strokeDasharray="4 3" />
        <ReferenceLine y={30} stroke="var(--bord)" strokeDasharray="4 3" />
        <Tooltip formatter={(v) => nombre(v, 1)} contentStyle={{ background: "var(--surface)", borderColor: "var(--bord)" }} />
        <Line isAnimationActive={false} dataKey="rsi" name="RSI 14" stroke="var(--accent)" strokeWidth={1.5} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

function Provenance({ etat }) {
  if (!etat.source) return <Pastille>Source : en attente de la première barre</Pastille>;
  return (
    <Pastille ton={etat.donnees_en_direct ? "ok" : "attention"}>
      {etat.libelle_source} ({etat.source})
    </Pastille>
  );
}

function Controles({ etat }) {
  const c = etat.compteurs;
  return (
    <div className="grille serree">
      <Carte titre="Barres reçues" valeur={nombre(c.instantane + c.direct, 0)} detail={`${c.instantane} à l'ouverture, ${c.direct} en direct`} />
      <Carte titre="Doublons ignorés" valeur={nombre(c.doublons_ignores, 0)} detail="clé : horodatage et contrat" />
      <Carte titre="Hors contrat Bougie" valeur={nombre(c.hors_contrat, 0)} detail="écartées avant tout calcul" />
      <Carte titre="En retard" valeur={nombre(c.en_retard_ignorees, 0)} detail="hors indicateurs (D-026)" />
      <Carte titre="Révisions" valeur={nombre(c.revisions, 0)} detail="tracées, non appliquées" />
      <Carte titre="Alertes" valeur={nombre(c.alertes, 0)} detail={etat.derniere_alerte ? `dernière : ${etat.derniere_alerte.type}` : "aucune"} />
      <Carte titre="Battements" valeur={nombre(c.battements, 0)} detail={etat.dernier_battement ? `serveur : ${heure(etat.dernier_battement)} UTC` : "toutes les 5 s"} />
      <Carte titre="Reconnexions" valeur={nombre(c.reconnexions, 0)} />
    </div>
  );
}

function Vue({ etat }) {
  const [ton, libelle] = STATUT[etat.statut] ?? ["neutre", etat.statut];
  const ind = etat.indicateurs ?? {};
  const derniere = etat.derniere_barre;
  const delai = etat.secondes_depuis_derniere_reception;
  return (
    <>
      <div className="pastilles">
        <Pastille ton={ton}>{libelle}</Pastille>
        <Provenance etat={etat} />
        <Pastille>
          {etat.instrument_id} · barres {etat.horizon}
        </Pastille>
      </div>
      {etat.signaux_suspendus && etat.statut !== "arrete" && (
        <p className="alerte avertissement" role="alert">
          Aucune barre récente : la surveillance est suspendue, aucun signal n'est produit sur des données figées.
        </p>
      )}
      <div className="grille">
        <Carte
          titre="Dernière clôture"
          valeur={derniere ? nombre(derniere.close) : NON_DISPONIBLE}
          detail={derniere ? dateHeure(derniere.timestamp) : "en attente"}
        />
        <Carte titre="Reçue il y a" valeur={delai === null ? NON_DISPONIBLE : `${nombre(delai, 1)} s`} detail="heure de réception locale" />
        <Carte titre="RSI 14" valeur={nombre(ind.rsi_14, 1)} detail="Wilder, barres 1 s" />
        <Carte titre="ATR 14" valeur={nombre(ind.atr_14)} detail="points" />
        <Carte titre="MACD" valeur={nombre(ind.macd)} detail={`signal ${nombre(ind.macd_signal)}`} />
      </div>
      <div className="panneau">
        <h3>Prix et moyennes du moteur D2</h3>
        {etat.points.length ? <GraphiquePrix points={etat.points} /> : <Chargement texte="En attente des premières barres…" />}
        {etat.points.length > 0 && <GraphiqueRsi points={etat.points} />}
        <p className="note">
          Indicateurs D2 recalculés sur un état séparé, à titre de surveillance : le signal quantitatif journalier et le
          paper-trading D8 ne sont pas modifiés par ce flux.
        </p>
      </div>
      <div className="panneau">
        <h3>Contrôles du contrat de flux</h3>
        <Controles etat={etat} />
      </div>
      <div className="panneau">
        <h3>Journal du flux</h3>
        {etat.journal.length === 0 ? (
          <p className="note">Aucun événement.</p>
        ) : (
          <ul className="evenements">
            {etat.journal.map((e, i) => (
              <li key={`${e.horodatage}-${i}`}>
                <Pastille ton={["alerte", "erreur", "coupure"].includes(e.type) ? "attention" : "neutre"}>
                  {LIBELLE_JOURNAL[e.type] ?? e.type}
                </Pastille>
                <span>
                  {heure(e.horodatage)} UTC : {e.detail}
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="note">Adresse : {etat.adresse ?? NON_DISPONIBLE}</p>
      </div>
    </>
  );
}

export default function FluxTempsReel({ instrument }) {
  const [actif, setActif] = useState(false);
  const [action, setAction] = useState({ enCours: false, erreur: null });
  const etat = useDonnees(() => api.etatFlux(instrument), [instrument, actif], actif ? INTERVALLE_MS : null);
  // L'écoute est portée par le moteur : une page ouverte pendant une écoute en cours se met à jour d'elle-même.
  const statutMoteur = etat.donnees?.statut;
  useEffect(() => {
    if (statutMoteur) setActif(statutMoteur !== "arrete");
  }, [statutMoteur]);

  const executer = async (appel, prochainActif) => {
    setAction({ enCours: true, erreur: null });
    try {
      await appel();
      setActif(prochainActif);
      await etat.recharger();
      setAction({ enCours: false, erreur: null });
    } catch (erreur) {
      setAction({ enCours: false, erreur });
    }
  };

  const nonDemarre = etat.erreur?.statut === 404;
  const enEcoute = actif && etat.donnees && etat.donnees.statut !== "arrete";

  return (
    <section aria-label="Flux temps réel">
      <div className="titre-section">
        <h2>Flux temps réel de la Piste Data</h2>
        <div className="boutons">
          <button onClick={() => executer(() => api.demarrerFlux(instrument), true)} disabled={action.enCours || enEcoute}>
            {etat.donnees ? "Redémarrer l'écoute" : "Démarrer l'écoute"}
          </button>
          <button className="secondaire" onClick={() => executer(() => api.arreterFlux(instrument), false)} disabled={action.enCours || !enEcoute}>
            Arrêter
          </button>
        </div>
      </div>
      <Erreur erreur={action.erreur} />
      {etat.chargement && <Chargement texte="Lecture de l'état du flux…" />}
      {!etat.chargement && nonDemarre && !etat.donnees && (
        <p className="note">
          L'écoute n'est pas démarrée. Le moteur se connecte au flux WebSocket de la Piste Data (adresse PISTE_DATA_WS_URL ;
          par défaut, le simulateur local du paquet Data sur le port 8765).
        </p>
      )}
      {!nonDemarre && !etat.donnees && <Erreur erreur={etat.erreur} />}
      {etat.donnees && <Vue etat={etat.donnees} />}
    </section>
  );
}
