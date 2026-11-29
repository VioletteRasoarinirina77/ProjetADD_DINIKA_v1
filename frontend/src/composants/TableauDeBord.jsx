import { api } from "../api";
import {
  LIBELLE_CONVICTION,
  LIBELLE_DECISION,
  LIBELLE_EFFET,
  LIBELLE_MODE,
  LIBELLE_NIVEAU,
  NON_DISPONIBLE,
  date,
  dateHeure,
  dollars,
  niveauxDisponibles,
  nombre,
  pourcentage,
} from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Courbe, Erreur, Pastille } from "./Etat";

const INTERVALLE_ACTUALISATION_MS = 30000;

function PanneauMarche({ tableau }) {
  const bougies = tableau.bougies;
  const derniere = bougies[bougies.length - 1];
  const precedente = bougies[bougies.length - 2];
  const variation = precedente ? derniere.close / precedente.close - 1 : null;
  return (
    <article className="panneau" aria-label="Panneau marché">
      <h3>Marché</h3>
      <p className="valeur-principale">{nombre(derniere.close)}</p>
      <p className="note">
        Clôture du {date(derniere.timestamp)} · variation {pourcentage(variation, 2)} · volume{" "}
        {nombre(derniere.volume, 0)}
      </p>
      <Courbe
        points={bougies.map((b) => ({ date: b.timestamp.slice(0, 10), cloture: b.close }))}
        x="date"
        y="cloture"
        nom="Clôture"
        hauteur={170}
      />
      <p className="note">{tableau.libelle_origine}</p>
    </article>
  );
}

function PanneauRisqueSynthese({ tableau }) {
  const s = tableau.signal;
  const niveaux = niveauxDisponibles(s);
  return (
    <article className="panneau" aria-label="Panneau risque">
      <h3>Risque</h3>
      <div className="grille serree">
        <Carte titre="Niveau" valeur={s.niveau_risque ? LIBELLE_NIVEAU[s.niveau_risque] : NON_DISPONIBLE} />
        <Carte titre="Taille" valeur={`${s.risque.taille_position_recommandee} contrat(s)`} />
        <Carte titre="Stop-loss" valeur={niveaux ? nombre(s.risque.stop_loss) : NON_DISPONIBLE} />
        <Carte titre="Take-profit" valeur={niveaux ? nombre(s.risque.take_profit) : NON_DISPONIBLE} />
        <Carte titre="Risque engagé" valeur={pourcentage(s.risque.pourcentage_risque_engage, 2)} />
        <Carte titre="Taux historique" valeur={pourcentage(s.taux_reussite_historique)} />
      </div>
      <p className="note">{s.protocole_backtest ?? "aucun protocole"} : résultat passé, jamais une probabilité de gain.</p>
    </article>
  );
}

function PanneauDecision({ tableau }) {
  const d = tableau.decision;
  const sentiment = d.sentiment;
  return (
    <article className="panneau" aria-label="Panneau décision et sentiment">
      <h3>Décision et sentiment</h3>
      <p className="valeur-principale">{LIBELLE_DECISION[d.decision]}</p>
      <p>
        <Pastille ton={d.mode_fusion === "complet" ? "ok" : "attention"}>{LIBELLE_MODE[d.mode_fusion]}</Pastille>{" "}
        <Pastille>conviction : {d.conviction ? LIBELLE_CONVICTION[d.conviction] : NON_DISPONIBLE}</Pastille>
      </p>
      <p>{d.explication}</p>
      {sentiment ? (
        <p className="note">
          Sentiment {sentiment.label}, confiance {pourcentage(sentiment.confiance, 0)}, {sentiment.nb_actualites}{" "}
          actualité(s).
        </p>
      ) : (
        <p className="note">Sentiment non disponible : la décision repose sur le seul signal quantitatif.</p>
      )}
      <ul className="facteurs">
        {d.facteurs.map((f) => (
          <li key={`${f.source}-${f.libelle}`}>
            <span>{f.libelle}</span>
            <Pastille>{LIBELLE_EFFET[f.effet]}</Pastille>
          </li>
        ))}
      </ul>
    </article>
  );
}

// Tableau de bord D7 : marché, risque, décision, alertes et simulation, depuis GET /dashboard/{id}.
export default function TableauDeBord({ instrument }) {
  const tableau = useDonnees(() => api.tableauDeBord(instrument), [instrument], INTERVALLE_ACTUALISATION_MS);
  if (tableau.chargement) return <Chargement texte="Assemblage du tableau de bord…" />;
  if (!tableau.donnees) return <Erreur erreur={tableau.erreur} />;
  const t = tableau.donnees;
  const simulation = t.simulation;

  return (
    <section aria-label="Tableau de bord">
      <Erreur erreur={tableau.erreur} />
      <div className="titre-section">
        <h2>Tableau de bord</h2>
        <p className="note">
          Actualisé le {dateHeure(t.genere_le)} · calculé en {nombre(t.duree_calcul_secondes)} s · signal v
          {t.signal.version_contrat} · données v{t.provenance.dataset_version ?? "?"}
        </p>
      </div>
      <div className="alertes">
        {t.alertes.length === 0 && <p className="alerte ok">Aucune alerte de risque.</p>}
        {t.alertes.map((a) => (
          <p key={a.code} className={`alerte ${a.niveau}`}>
            {a.message}
          </p>
        ))}
      </div>
      <div className="trois-colonnes">
        <PanneauMarche tableau={t} />
        <PanneauRisqueSynthese tableau={t} />
        <PanneauDecision tableau={t} />
      </div>
      <h3>Paper-trading en direct</h3>
      <div className="grille">
        <Carte titre="Capital virtuel" valeur={dollars(simulation.capital)} detail={`départ : ${dollars(simulation.capital_initial)}`} />
        <Carte titre="Résultat" valeur={dollars(simulation.pnl_dollars)} />
        <Carte titre="Trades clôturés" valeur={simulation.nb_trades} />
        <Carte titre="Positions ouvertes" valeur={simulation.positions_ouvertes.length} />
        <Carte titre="Ordres en attente" valeur={simulation.ordres_en_attente.length} />
      </div>
    </section>
  );
}
