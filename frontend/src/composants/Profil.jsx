// Profil du trader : préférences locales (nom, instrument, page d'accueil, thème) et règles de risque appliquées.
// DINIKA n'a pas de comptes : rien n'est envoyé au serveur, et les règles de risque sont en lecture seule.
import { api } from "../api";
import { pourcentage, nombre } from "../format";
import { RUBRIQUES } from "../navigation";
import { initiales } from "../preferences";
import { useDonnees } from "../useDonnees";

const THEMES = [
  ["auto", "Automatique (selon l'appareil)"],
  ["light", "Clair"],
  ["dark", "Sombre"],
];

export default function Profil({ instruments, preferences, modifier, reinitialiser }) {
  const sante = useDonnees(() => api.sante(), []);
  const { nom, instrument, accueil, theme } = preferences;

  return (
    <section className="profil">
      <div className="panneau carte-profil">
        <span className="avatar grand" aria-hidden="true">
          {initiales(nom)}
        </span>
        <div>
          <h2>{nom?.trim() || "Trader"}</h2>
          <p className="note">Espace Trader DINIKA · simulation uniquement, aucun ordre réel</p>
        </div>
      </div>

      <div className="deux-colonnes">
        <div className="panneau">
          <h3>Mes préférences</h3>
          <div className="formulaire">
            <label>
              Nom affiché
              <input value={nom} maxLength={40} placeholder="Votre nom" onChange={(e) => modifier("nom", e.target.value)} />
            </label>
            <label>
              Instrument par défaut
              <select value={instrument} onChange={(e) => modifier("instrument", e.target.value)}>
                <option value="">Premier instrument disponible</option>
                {instruments.map((i) => (
                  <option key={i.instrument_id} value={i.instrument_id} disabled={!i.disponible}>
                    {i.instrument_id} — {i.libelle ?? i.instrument_id}
                    {i.disponible ? "" : " — non autorisé"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Page d'accueil
              <select value={accueil} onChange={(e) => modifier("accueil", e.target.value)}>
                {RUBRIQUES.map((r) => (
                  <option key={r.id} value={r.pages[0]}>
                    {r.libelle}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Thème
              <select value={theme} onChange={(e) => modifier("theme", e.target.value)}>
                {THEMES.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="boutons">
            <button className="secondaire" onClick={reinitialiser}>
              Réinitialiser mes préférences
            </button>
          </div>
          <p className="alerte info">
            Pas de compte ni de mot de passe : DINIKA ne gère pas d'authentification. Ces préférences sont enregistrées
            uniquement dans ce navigateur.
          </p>
        </div>

        <div className="panneau">
          <h3>Services</h3>
          {sante.chargement && <p className="etat">Vérification…</p>}
          {sante.erreur && <p className="alerte avertissement">API quantitative injoignable.</p>}
          {sante.donnees && (
            <table>
              <tbody>
                <tr>
                  <th scope="row">API quantitative</th>
                  <td>Version {sante.donnees.version}</td>
                </tr>
                <tr>
                  <th scope="row">Historique PostgreSQL</th>
                  <td>{sante.donnees.stockage === "ok" ? "Connecté" : sante.donnees.stockage}</td>
                </tr>
                <tr>
                  <th scope="row">Instruments configurés</th>
                  <td>{sante.donnees.instruments_configures?.join(", ") ?? "—"}</td>
                </tr>
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="panneau">
        <h3>Mes règles de risque</h3>
        <p className="note">Lues dans la configuration du moteur (D4) ; elles ne se modifient pas depuis l'interface.</p>
        <div className="defilement">
          <table>
            <thead>
              <tr>
                <th>Instrument</th>
                <th>Capital virtuel</th>
                <th>Risque par trade</th>
                <th>Stop-loss</th>
                <th>Take-profit</th>
                <th>Valeur d'un point</th>
                <th>Tick</th>
              </tr>
            </thead>
            <tbody>
              {instruments.map((i) => (
                <tr key={i.instrument_id}>
                  <td>
                    {i.instrument_id}
                    {i.disponible ? "" : " (non autorisé)"}
                  </td>
                  <td>{nombre(i.capital_virtuel_defaut, 0)} $</td>
                  <td>{pourcentage(i.pourcentage_risque_par_trade)}</td>
                  <td>{nombre(i.multiplicateur_atr_stop, 1)} × ATR</td>
                  <td>{nombre(i.ratio_risque_gain, 1)} × distance du stop</td>
                  <td>{nombre(i.multiplicateur_contrat, 0)} $</td>
                  <td>{nombre(i.taille_tick, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
