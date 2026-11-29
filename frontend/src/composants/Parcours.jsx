import { useState } from "react";
import { api } from "../api";
import {
  LIBELLE_DECISION,
  LIBELLE_MODE,
  LIBELLE_NIVEAU,
  NON_DISPONIBLE,
  date,
  dollars,
  nombre,
  pourcentage,
} from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Erreur, Pastille } from "./Etat";
import SchemaWalkForward from "./SchemaWalkForward";

const TAILLE_CAMPAGNE = 250;

// Limites à annoncer en démonstration : ce qui ne dépend pas de la piste Quant reste signalé comme tel.
const LIMITES = [
  "Données gelées : aucune nouvelle bougie n'arrive tant que le flux de la piste Data n'est pas branché.",
  "Un seul instrument réel (ES) : le critère D8 de deux instruments reste à atteindre.",
  "Sentiment : le service de la piste IA n'est pas connecté, la décision est donc technique seule.",
];

function Donnees({ t }) {
  const p = t.provenance;
  return (
    <>
      <p>
        Le moteur ne lit que le pack gelé de la piste Data. Son empreinte SHA-256 est vérifiée avant tout calcul : un fichier
        modifié est refusé.
      </p>
      <div className="grille serree">
        <Carte titre="Jeu de données" valeur={`v${p.dataset_version ?? "?"}`} detail={p.dataset_name} />
        <Carte titre="Intégrité" valeur={p.integrite_verifiee ? "Vérifiée" : NON_DISPONIBLE} />
        <Carte titre="Empreinte" valeur={p.sha256 ? `${p.sha256.slice(0, 10)}…` : NON_DISPONIBLE} />
        <Carte titre="Dernière bougie" valeur={date(t.signal.timestamp)} />
      </div>
    </>
  );
}

function Indicateurs({ t }) {
  const i = t.signal.indicateurs;
  const entree = t.signal.signal_entree;
  return (
    <>
      <p>
        À chaque bougie, D2 met à jour ses indicateurs sans recalculer l'historique. La règle est simple : entrée quand la
        clôture repasse au-dessus de sa moyenne SMA-20.
      </p>
      <div className="grille serree">
        <Carte titre="SMA-20" valeur={nombre(i.sma_20)} />
        <Carte titre="EMA-20" valeur={nombre(i.ema_20)} />
        <Carte titre="RSI-14" valeur={nombre(i.rsi_14, 1)} />
        <Carte titre="ATR-14" valeur={nombre(i.atr_14)} detail="volatilité, en points" />
        <Carte
          titre="Signal d'entrée"
          valeur={entree === null ? NON_DISPONIBLE : entree ? "Croisement haussier" : "Aucun"}
          detail="« Aucun » ne veut pas dire « vendre »"
        />
      </div>
    </>
  );
}

function Validation({ t }) {
  const v = t.signal.validation;
  const protocole = v?.protocole;
  return (
    <>
      <p>
        D3 rejoue la stratégie comme si le futur était inconnu : le stop est choisi sur une fenêtre passée, puis seul le résultat
        sur la fenêtre suivante compte.
      </p>
      {protocole && <SchemaWalkForward tailleTrain={protocole.taille_train} tailleTest={protocole.taille_test} />}
      <div className="grille serree">
        <Carte titre="Trades" valeur={v?.nb_trades ?? NON_DISPONIBLE} />
        <Carte titre="Taux de réussite" valeur={pourcentage(v?.taux_reussite)} />
        <Carte titre="Sharpe (√252)" valeur={nombre(v?.sharpe, 3)} />
        <Carte titre="Drawdown maximal" valeur={pourcentage(v?.drawdown_max)} />
      </div>
      <p className="note">{t.signal.protocole_backtest ?? "aucun protocole"} : un résultat passé, jamais une promesse de gain.</p>
    </>
  );
}

function Risque({ t, config }) {
  const r = t.signal.risque;
  return (
    <>
      <p>
        D4 décide combien engager : au plus {pourcentage(config.pourcentage_risque_par_trade, 0)} du capital par trade, en contrats
        entiers, avec un stop calé sur la volatilité et arrondi au tick du contrat.
      </p>
      <div className="grille serree">
        <Carte titre="Taille" valeur={`${r.taille_position_recommandee} contrat(s)`} />
        <Carte titre="Stop-loss" valeur={nombre(r.stop_loss)} />
        <Carte titre="Take-profit" valeur={nombre(r.take_profit)} />
        <Carte titre="Risque engagé" valeur={pourcentage(r.pourcentage_risque_engage, 2)} />
        <Carte titre="Niveau" valeur={t.signal.niveau_risque ? LIBELLE_NIVEAU[t.signal.niveau_risque] : NON_DISPONIBLE} />
      </div>
    </>
  );
}

function Decision({ t }) {
  const d = t.decision;
  return (
    <>
      <p>
        La décision suit le contrat « Signal fusionné » de la piste IA. Le sentiment peut confirmer ou suspendre une entrée, mais
        ne peut jamais en créer une, ni changer la taille ou les stops.
      </p>
      <p className="valeur-principale">{LIBELLE_DECISION[d.decision]}</p>
      <p>
        <Pastille ton={d.mode_fusion === "complet" ? "ok" : "attention"}>{LIBELLE_MODE[d.mode_fusion]}</Pastille>
      </p>
      <p>{d.explication}</p>
    </>
  );
}

function Simulation({ instrument }) {
  const campagne = useDonnees(() => api.campagne(instrument, TAILLE_CAMPAGNE), [instrument]);
  const c = campagne.donnees;
  return (
    <>
      <p>
        D8 rejoue les décisions sur des bougies que le backtest n'a jamais vues : entrée à l'ouverture suivante, stop et objectif
        testés à chaque bougie, coûts inclus, journal horodaté, et aucun ordre réel.
      </p>
      {campagne.chargement && <Chargement texte="Rejeu de la zone hors-échantillon…" />}
      <Erreur erreur={campagne.erreur} />
      {c && (
        <div className="grille serree">
          <Carte titre="Bougies rejouées" valeur={c.taille_hors_echantillon} detail={`depuis le ${date(c.debut_zone_hors_echantillon)}`} />
          <Carte titre="Trades" valeur={c.nb_trades} />
          <Carte titre="Rendement" valeur={pourcentage(c.rendement, 2)} detail="échantillon trop court pour conclure" />
          <Carte titre="Capital final" valeur={dollars(c.capital_final)} />
        </div>
      )}
    </>
  );
}

const ETAPES = [
  { id: "donnees", code: "D1 → D2", titre: "Données contrôlées", onglet: "historique", Contenu: Donnees },
  { id: "indicateurs", code: "D2", titre: "Indicateurs et signal", onglet: "indicateurs", Contenu: Indicateurs },
  { id: "validation", code: "D3", titre: "Validation walk-forward", onglet: "backtest", Contenu: Validation },
  { id: "risque", code: "D4", titre: "Gestion du risque", onglet: "risque", Contenu: Risque },
  { id: "decision", code: "D6 → D8", titre: "Décision expliquée", onglet: "tableau", Contenu: Decision },
  { id: "simulation", code: "D8", titre: "Paper-trading", onglet: "simulation", Contenu: Simulation },
];

// Parcours de démonstration : suit une décision de la donnée brute à la simulation, avec les valeurs réelles du moteur.
export default function Parcours({ instrument, config, surOnglet }) {
  const tableau = useDonnees(() => api.tableauDeBord(instrument), [instrument]);
  const [rang, setRang] = useState(0);

  if (tableau.chargement) return <Chargement texte="Préparation de la démonstration…" />;
  if (!tableau.donnees) return <Erreur erreur={tableau.erreur} />;
  const etape = ETAPES[rang];
  const { Contenu } = etape;

  return (
    <section aria-label="Démonstration">
      <h2>De la donnée à la décision simulée</h2>
      <p className="note">Toutes les valeurs ci-dessous viennent du moteur en fonctionnement, sur l'instrument {instrument}.</p>
      <ol className="etapes">
        {ETAPES.map((e, i) => (
          <li key={e.id}>
            <button
              className={i === rang ? "actif" : i < rang ? "faite" : ""}
              aria-current={i === rang ? "step" : undefined}
              onClick={() => setRang(i)}
            >
              <span className="etape-code">{e.code}</span>
              {e.titre}
            </button>
          </li>
        ))}
      </ol>
      <article className="panneau etape-contenu">
        <h3>
          Étape {rang + 1} sur {ETAPES.length} : {etape.titre}
        </h3>
        <Contenu t={tableau.donnees} config={config} instrument={instrument} />
        <div className="commandes">
          <button className="secondaire" disabled={rang === 0} onClick={() => setRang(rang - 1)}>
            Étape précédente
          </button>
          <button disabled={rang === ETAPES.length - 1} onClick={() => setRang(rang + 1)}>
            Étape suivante
          </button>
          <button className="secondaire" onClick={() => surOnglet(etape.onglet)}>
            Voir le détail
          </button>
        </div>
      </article>
      <h3>Limites à connaître</h3>
      <ul className="limites">
        {LIMITES.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
    </section>
  );
}
