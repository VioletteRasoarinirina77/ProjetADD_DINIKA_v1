import { useState } from "react";
import { api } from "../api";
import {
  LIBELLE_CONVICTION,
  LIBELLE_DECISION,
  LIBELLE_EVENEMENT,
  LIBELLE_MODE,
  NON_DISPONIBLE,
  date,
  dateHeure,
  dollars,
  motif,
  nombre,
  pourcentage,
} from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Courbe, Erreur, Pastille } from "./Etat";
import RejeuCampagne from "./RejeuCampagne";

const TAILLE_CAMPAGNE_DEFAUT = 250;

function resume(evenement) {
  const d = evenement.details;
  if (evenement.type === "decision") {
    const mode = d.mode_fusion ? `, ${LIBELLE_MODE[d.mode_fusion]}` : "";
    return `${LIBELLE_DECISION[d.decision]} (${d.source}${mode})${d.ordre_accepte ? " — ordre accepté" : ""}`;
  }
  if (evenement.type === "ordre_ignore") return `motif : ${motif(d.motif)}`;
  if (evenement.type === "entree") return `${d.taille} contrat(s) à ${nombre(d.prix_entree)}`;
  return `${motif(d.motif_sortie)} à ${nombre(d.prix_sortie)} — ${dollars(d.pnl_dollars)}`;
}

function exporterJournal(evenements, instrument) {
  const lignes = evenements.map((e) =>
    [e.horodatage, e.type, e.instrument_id, JSON.stringify(resume(e))].join(";"),
  );
  const contenu = ["horodatage;evenement;instrument;detail", ...lignes].join("\n");
  const lien = document.createElement("a");
  lien.href = URL.createObjectURL(new Blob([contenu], { type: "text/csv;charset=utf-8" }));
  lien.download = `journal_d8_${instrument}.csv`;
  lien.click();
  URL.revokeObjectURL(lien.href);
}

function DecisionCourante({ instrument, fusion, surDecision, enCours }) {
  const f = fusion;
  return (
    <div className="panneau">
      <h3>Décision proposée</h3>
      <p className="valeur-principale">{LIBELLE_DECISION[f.decision]}</p>
      <p>
        <Pastille ton={f.mode_fusion === "complet" ? "ok" : "attention"}>{LIBELLE_MODE[f.mode_fusion]}</Pastille>{" "}
        <Pastille>conviction : {f.conviction ? LIBELLE_CONVICTION[f.conviction] : NON_DISPONIBLE}</Pastille>
      </p>
      <p>{f.explication}</p>
      <div className="boutons">
        <button onClick={() => surDecision(() => api.appliquerSignalFusionne(instrument))} disabled={enCours}>
          Appliquer cette décision
        </button>
        <button
          className="secondaire"
          onClick={() =>
            surDecision(() =>
              api.decision({ instrument_id: instrument, decision: "attendre", source: "quant", justification: "choix manuel" }),
            )
          }
          disabled={enCours}
        >
          Tracer « attendre »
        </button>
      </div>
      <p className="note">Une entrée est exécutée à l'ouverture de la bougie suivante, jamais sur un prix déjà connu.</p>
    </div>
  );
}

function PositionsEtOrdres({ performance }) {
  const { positions_ouvertes: positions, ordres_en_attente: ordres } = performance;
  return (
    <div className="panneau">
      <h3>Positions et ordres</h3>
      {positions.length === 0 && ordres.length === 0 && <p>Aucune position ouverte, aucun ordre en attente.</p>}
      {positions.map((p) => (
        <p key={p.instrument_id}>
          <strong>{p.instrument_id}</strong> : {p.taille} contrat(s) à {nombre(p.prix_entree)}, stop {nombre(p.stop_loss)},
          take-profit {nombre(p.take_profit)}, exposition {dollars(p.exposition_dollars)}
        </p>
      ))}
      {ordres.map((o) => (
        <p key={o.instrument_id}>
          <strong>{o.instrument_id}</strong> : ordre décidé sur la bougie du {date(o.decision_ts)}, en attente de la bougie
          suivante.
        </p>
      ))}
      {ordres.length > 0 && (
        <p className="alerte info">
          Les données du pack sont gelées : l'ordre s'exécutera à l'arrivée d'une nouvelle bougie (POST /bougie), pas avant.
        </p>
      )}
    </div>
  );
}

function Journal({ instrument, journal }) {
  const evenements = journal.donnees ?? [];
  return (
    <>
      <div className="titre-section">
        <h3>Journal horodaté</h3>
        <button className="secondaire" disabled={!evenements.length} onClick={() => exporterJournal(evenements, instrument)}>
          Exporter en CSV
        </button>
      </div>
      <Erreur erreur={journal.erreur} />
      {evenements.length === 0 && !journal.chargement && <p>Le journal est vide.</p>}
      {evenements.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Horodatage</th>
              <th>Événement</th>
              <th>Détail</th>
            </tr>
          </thead>
          <tbody>
            {evenements
              .slice()
              .reverse()
              .map((e, i) => (
                <tr key={i}>
                  <td>{dateHeure(e.horodatage)}</td>
                  <td>{LIBELLE_EVENEMENT[e.type]}</td>
                  <td>{resume(e)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function Campagne({ instrument }) {
  const [taille, setTaille] = useState(TAILLE_CAMPAGNE_DEFAUT);
  const [demandee, setDemandee] = useState(TAILLE_CAMPAGNE_DEFAUT);
  const campagne = useDonnees(() => api.campagne(instrument, demandee), [instrument, demandee]);
  const c = campagne.donnees;
  const points = c
    ? [
        { date: date(c.debut_zone_hors_echantillon), capital: c.capital_initial },
        ...c.journal.map((t) => ({ date: date(t.sortie_ts), capital: t.capital_apres })),
      ]
    : [];

  return (
    <>
      <h3>Campagne hors-échantillon</h3>
      <p className="note">
        Rejeu sur les bougies les plus récentes, jamais utilisées par le backtest : le stop est calibré sur la zone de
        validation, puis appliqué tel quel. Un seul instrument réel est disponible à ce jour.
      </p>
      <form
        className="formulaire"
        onSubmit={(e) => {
          e.preventDefault();
          setDemandee(taille);
        }}
      >
        <label>
          Bougies hors-échantillon
          <input type="number" min="20" max="2000" value={taille} onChange={(e) => setTaille(Number(e.target.value))} />
        </label>
        <button type="submit">Rejouer</button>
      </form>
      {campagne.chargement && <Chargement texte="Rejeu de la zone hors-échantillon…" />}
      <Erreur erreur={campagne.erreur} />
      {c && (
        <>
          <div className="grille">
            <Carte titre="Capital final" valeur={dollars(c.capital_final)} detail={`départ : ${dollars(c.capital_initial)}`} />
            <Carte titre="Rendement" valeur={pourcentage(c.rendement, 2)} />
            <Carte titre="Trades" valeur={c.nb_trades} />
            <Carte titre="Taux de réussite" valeur={pourcentage(c.taux_reussite)} />
            <Carte titre="Drawdown maximal" valeur={pourcentage(c.drawdown_max, 2)} />
            <Carte titre="Stop calibré" valeur={`${nombre(c.multiplicateur_atr_utilise, 1)} × ATR`} />
          </div>
          <RejeuCampagne instrument={instrument} campagne={c} />
          <h3>Courbe de capital de la campagne</h3>
          {points.length > 1 && <Courbe points={points} x="date" y="capital" nom="Capital" />}
          <table>
            <thead>
              <tr>
                <th>Entrée</th>
                <th>Sortie</th>
                <th>Contrats</th>
                <th>Prix d'entrée</th>
                <th>Prix de sortie</th>
                <th>Motif</th>
                <th>Résultat</th>
                <th>Capital après</th>
              </tr>
            </thead>
            <tbody>
              {c.journal.map((t) => (
                <tr key={t.entree_ts}>
                  <td>{date(t.entree_ts)}</td>
                  <td>{date(t.sortie_ts)}</td>
                  <td>{t.taille_position}</td>
                  <td>{nombre(t.prix_entree)}</td>
                  <td>{nombre(t.prix_sortie)}</td>
                  <td>{motif(t.motif_sortie)}</td>
                  <td>{dollars(t.pnl_dollars)}</td>
                  <td>{dollars(t.capital_apres)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">
            {c.avertissement} Données version {c.provenance.dataset_version ?? "non versionnée"}.
          </p>
        </>
      )}
    </>
  );
}

// Paper-trading D8 : décision courante, positions, journal horodaté et campagne hors-échantillon. Aucun ordre réel.
export default function PaperTrading({ instrument }) {
  const performance = useDonnees(() => api.performance(), [instrument]);
  const journal = useDonnees(() => api.journal(instrument), [instrument]);
  const fusion = useDonnees(() => api.signalFusionne(instrument), [instrument]);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  const decider = async (envoyer) => {
    setErreur(null);
    setEnCours(true);
    try {
      await envoyer();
      await Promise.all([performance.recharger(), journal.recharger()]);
    } catch (e) {
      setErreur(e);
    } finally {
      setEnCours(false);
    }
  };

  if (performance.chargement || fusion.chargement) return <Chargement texte="Chargement de la simulation…" />;
  if (!performance.donnees) return <Erreur erreur={performance.erreur} />;
  const p = performance.donnees;
  const courbe = p.courbe_capital.map((capital, i) => ({ trade: i, capital }));

  return (
    <section aria-label="Paper-trading">
      <h2>Paper-trading</h2>
      <div className="grille">
        <Carte titre="Capital virtuel" valeur={dollars(p.capital)} detail={`départ : ${dollars(p.capital_initial)}`} />
        <Carte titre="Résultat" valeur={dollars(p.pnl_dollars)} />
        <Carte titre="Trades clôturés" valeur={p.nb_trades} />
        <Carte titre="Taux de réussite" valeur={pourcentage(p.taux_reussite)} />
      </div>
      <Erreur erreur={erreur ?? fusion.erreur} />
      <div className="deux-colonnes">
        {fusion.donnees && (
          <DecisionCourante instrument={instrument} fusion={fusion.donnees} surDecision={decider} enCours={enCours} />
        )}
        <PositionsEtOrdres performance={p} />
      </div>
      {courbe.length > 1 && (
        <>
          <h3>Courbe de capital</h3>
          <Courbe points={courbe} x="trade" y="capital" nom="Capital" />
        </>
      )}
      <Journal instrument={instrument} journal={journal} />
      <Campagne instrument={instrument} />
    </section>
  );
}
