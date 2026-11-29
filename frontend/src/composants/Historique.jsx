import { useState } from "react";
import { api } from "../api";
import { LIBELLE_EVENEMENT, date, dateHeure, dollars, motif, nombre, pourcentage } from "../format";
import { useDonnees } from "../useDonnees";
import { Carte, Chargement, Erreur } from "./Etat";

const LIBELLE_TABLE = {
  backtests: "Backtests",
  trades: "Trades",
  signaux: "Signaux",
  evenements_simulation: "Événements D8",
  evaluations_ml: "Évaluations du modèle",
  campagnes_simulation: "Campagnes D8",
};

function TradesDuBacktest({ idBacktest }) {
  const trades = useDonnees(() => api.historiqueTrades(idBacktest), [idBacktest]);
  if (trades.chargement) return <Chargement texte="Lecture des trades…" />;
  if (!trades.donnees) return <Erreur erreur={trades.erreur} />;
  return (
    <>
      <h3>Trades du backtest sélectionné ({trades.donnees.length})</h3>
      <div className="defilement">
        <table>
          <thead>
            <tr>
              <th>N°</th>
              <th>Entrée</th>
              <th>Sortie</th>
              <th>Contrats</th>
              <th>Motif</th>
              <th>Résultat</th>
            </tr>
          </thead>
          <tbody>
            {trades.donnees.map((t) => (
              <tr key={t.numero}>
                <td>{t.numero}</td>
                <td>{date(t.entree_ts)}</td>
                <td>{date(t.sortie_ts)}</td>
                <td>{t.taille}</td>
                <td>{motif(t.motif_sortie)}</td>
                <td>{dollars(t.pnl_dollars)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

// Historique PostgreSQL (D-042) : contenu de la base, backtests, campagnes D8, signaux et journal copié.
export default function Historique({ instrument }) {
  const resumeBase = useDonnees(() => api.historiqueResume(), []);
  const backtests = useDonnees(() => api.historiqueBacktests(instrument), [instrument]);
  const campagnes = useDonnees(() => api.historiqueCampagnes(instrument), [instrument]);
  const signaux = useDonnees(() => api.historiqueSignaux(instrument), [instrument]);
  const evenements = useDonnees(() => api.historiqueSimulation(instrument), [instrument]);
  const [selection, setSelection] = useState(null);

  if (resumeBase.chargement) return <Chargement texte="Lecture de la base…" />;
  if (resumeBase.erreur?.statut === 503) {
    return (
      <p className="alerte avertissement">
        {resumeBase.erreur.message} Lancez la base avec « docker compose up -d base-quant ».
      </p>
    );
  }
  return (
    <section aria-label="Historique">
      <Erreur erreur={resumeBase.erreur ?? backtests.erreur ?? campagnes.erreur ?? signaux.erreur ?? evenements.erreur} />
      <h2>Contenu de la base</h2>
      <div className="grille">
        {Object.entries(resumeBase.donnees ?? {}).map(([table, nb]) => (
          <Carte key={table} titre={LIBELLE_TABLE[table] ?? table} valeur={nombre(nb, 0)} />
        ))}
      </div>
      <h2>Backtests enregistrés</h2>
      {(backtests.donnees ?? []).length === 0 && <p>Aucun backtest enregistré : lancez-en un dans l'onglet Backtest.</p>}
      {(backtests.donnees ?? []).length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Protocole</th>
              <th>Données</th>
              <th>Trades</th>
              <th>Réussite</th>
              <th>Sharpe</th>
              <th>Drawdown</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {backtests.donnees.map((b) => (
              <tr key={b.id_backtest}>
                <td>{dateHeure(b.cree_le)}</td>
                <td>
                  {b.taille_train}/{b.taille_test}, test du {date(b.debut_test)} au {date(b.fin_test)}
                </td>
                <td>v{b.dataset_version ?? "?"}</td>
                <td>{b.nb_trades}</td>
                <td>{pourcentage(b.taux_reussite)}</td>
                <td>{nombre(b.sharpe, 3)}</td>
                <td>{pourcentage(b.drawdown_max)}</td>
                <td>
                  <button className="secondaire" onClick={() => setSelection(b.id_backtest)}>
                    Voir les trades
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {selection && <TradesDuBacktest idBacktest={selection} />}
      <h2>Campagnes D8 hors-échantillon</h2>
      {(campagnes.donnees ?? []).length === 0 && <p>Aucune campagne enregistrée : ouvrez l'onglet Paper-trading.</p>}
      {(campagnes.donnees ?? []).length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Zone</th>
              <th>Trades</th>
              <th>Capital initial</th>
              <th>Capital final</th>
              <th>Stop calibré</th>
              <th>Données</th>
            </tr>
          </thead>
          <tbody>
            {campagnes.donnees.map((c) => (
              <tr key={c.id}>
                <td>{dateHeure(c.cree_le)}</td>
                <td>
                  {c.taille_hors_echantillon} bougies depuis le {date(c.debut_zone)}
                </td>
                <td>{c.nb_trades}</td>
                <td>{dollars(c.capital_initial)}</td>
                <td>{dollars(c.capital_final)}</td>
                <td>{nombre(c.multiplicateur_atr, 1)} × ATR</td>
                <td>v{c.dataset_version ?? "?"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h2>Signaux publiés</h2>
      {(signaux.donnees ?? []).length === 0 && <p>Aucun signal enregistré.</p>}
      {(signaux.donnees ?? []).length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Publié le</th>
              <th>Bougie</th>
              <th>Signal d'entrée</th>
              <th>Taille</th>
              <th>Niveau de risque</th>
            </tr>
          </thead>
          <tbody>
            {signaux.donnees.map((s) => (
              <tr key={s.id}>
                <td>{dateHeure(s.publie_le)}</td>
                <td>{date(s.horodatage_bougie)}</td>
                <td>{s.signal_entree === null ? "non disponible" : s.signal_entree ? "oui" : "non"}</td>
                <td>{s.taille_position}</td>
                <td>{s.niveau_risque ?? "non disponible"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h2>Journal D8 copié en base</h2>
      {(evenements.donnees ?? []).length === 0 && <p>Aucun événement copié.</p>}
      {(evenements.donnees ?? []).length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Horodatage</th>
              <th>Type</th>
              <th>Instrument</th>
            </tr>
          </thead>
          <tbody>
            {evenements.donnees.map((e) => (
              <tr key={e.id}>
                <td>{dateHeure(e.horodatage)}</td>
                <td>{LIBELLE_EVENEMENT[e.type] ?? e.type}</td>
                <td>{e.instrument_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
