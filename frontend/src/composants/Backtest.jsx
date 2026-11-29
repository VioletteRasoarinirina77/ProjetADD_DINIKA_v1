import { useState } from "react";
import { api } from "../api";
import { date, dollars, nombre, pourcentage } from "../format";
import { Carte, Chargement, Erreur } from "./Etat";
import SchemaWalkForward from "./SchemaWalkForward";

const PROTOCOLES_COMPARES = [
  { taille_train: 60, taille_test: 20 },
  { taille_train: 250, taille_test: 60 },
  { taille_train: 500, taille_test: 120 },
];

// Backtest walk-forward D3 : protocole choisi, métriques publiées avec leur protocole et la provenance des données.
// Valeurs par défaut : protocole de référence et capital de l'instrument (config/instruments.py).
export default function Backtest({ instrument, config }) {
  const [demande, setDemande] = useState({
    taille_train: config.taille_train_reference,
    taille_test: config.taille_test_reference,
    capital_virtuel: config.capital_virtuel_defaut,
  });
  const [rapport, setRapport] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);
  const [comparaison, setComparaison] = useState(null);

  // Lancés l'un après l'autre : le service calcule un walk-forward à la fois.
  const comparer = async () => {
    setEnCours(true);
    setErreur(null);
    setComparaison(null);
    try {
      const lignes = [];
      for (const protocole of PROTOCOLES_COMPARES) {
        const reponse = await api.lancerBacktest({
          instrument_id: instrument,
          capital_virtuel: demande.capital_virtuel,
          ...protocole,
        });
        lignes.push({ ...protocole, ...reponse.resultat });
      }
      setComparaison(lignes);
    } catch (e) {
      setErreur(e);
    } finally {
      setEnCours(false);
    }
  };

  const lancer = async (evenement) => {
    evenement.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setRapport(await api.lancerBacktest({ instrument_id: instrument, ...demande }));
    } catch (e) {
      setErreur(e);
    } finally {
      setEnCours(false);
    }
  };

  const champ = (nom, libelle) => (
    <label>
      {libelle}
      <input
        type="number"
        min="1"
        value={demande[nom]}
        onChange={(e) => setDemande({ ...demande, [nom]: Number(e.target.value) })}
      />
    </label>
  );

  const r = rapport?.resultat;
  return (
    <section aria-label="Backtest">
      <h2>Backtest walk-forward</h2>
      <form className="formulaire" onSubmit={lancer}>
        {champ("taille_train", "Fenêtre d'apprentissage (bougies)")}
        {champ("taille_test", "Fenêtre de test (bougies)")}
        {champ("capital_virtuel", "Capital virtuel ($)")}
        <button type="submit" disabled={enCours}>
          {enCours ? "Calcul…" : "Lancer le backtest"}
        </button>
        <button type="button" className="secondaire" onClick={comparer} disabled={enCours}>
          Comparer les trois protocoles
        </button>
      </form>
      <SchemaWalkForward tailleTrain={demande.taille_train} tailleTest={demande.taille_test} />
      <Erreur erreur={erreur} />
      {enCours && <Chargement />}
      {comparaison && (
        <>
          <h3>Sensibilité au protocole</h3>
          <table>
            <thead>
              <tr>
                <th>Train / Test</th>
                <th>Trades</th>
                <th>Taux de réussite</th>
                <th>Sharpe (√252)</th>
                <th>Drawdown maximal</th>
              </tr>
            </thead>
            <tbody>
              {comparaison.map((l) => (
                <tr key={l.taille_train}>
                  <td>
                    {l.taille_train} / {l.taille_test}
                  </td>
                  <td>{l.nb_trades}</td>
                  <td>{pourcentage(l.taux_reussite)}</td>
                  <td>{nombre(l.sharpe, 3)}</td>
                  <td>{pourcentage(l.drawdown_max)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">Si les résultats restent proches d'un protocole à l'autre, ils dépendent moins du découpage choisi.</p>
        </>
      )}
      {r && (
        <>
          <div className="grille">
            <Carte titre="Trades" valeur={r.nb_trades} />
            <Carte titre="Taux de réussite" valeur={pourcentage(r.taux_reussite)} />
            <Carte titre="Sharpe (√252)" valeur={nombre(r.sharpe, 3)} />
            <Carte titre="Drawdown maximal" valeur={pourcentage(r.drawdown_max)} />
          </div>
          <p className="note">
            {r.protocole.nb_fenetres} fenêtres, zone de test du {date(r.protocole.debut_test)} au{" "}
            {date(r.protocole.fin_test)} ; capital {dollars(rapport.demande.capital_virtuel)} ; données version{" "}
            {rapport.provenance.dataset_version ?? "non versionnée"}
            {rapport.provenance.sha256 ? ` (SHA-256 ${rapport.provenance.sha256.slice(0, 12)}…)` : ""}.
            Identifiant : {rapport.id_backtest}.
          </p>
        </>
      )}
    </section>
  );
}
