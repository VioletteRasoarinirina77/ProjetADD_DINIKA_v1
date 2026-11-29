// Page D3 : le backtest walk-forward, puis le filtre d'apprentissage, ouvert à la demande par un bouton.
// Le filtre n'est calculé qu'au clic : son évaluation walk-forward prend une quinzaine de secondes.
import { useState } from "react";
import Backtest from "./Backtest";
import ModeleML from "./ModeleML";

export default function ValidationD3({ instrument, config, filtreOuvert = false }) {
  const [ouvert, setOuvert] = useState(filtreOuvert);
  return (
    <>
      <Backtest instrument={instrument} config={config} />
      <section className="panneau bloc-filtre" aria-label="Filtre d'apprentissage">
        <div className="titre-section">
          <div>
            <h3>Filtre d'apprentissage</h3>
            <p className="note">
              Un modèle d'apprentissage peut-il mieux trier les signaux que la règle seule ? Évaluation hors échantillon,
              avec le même protocole walk-forward.
            </p>
          </div>
          <button
            className={ouvert ? "secondaire" : ""}
            aria-expanded={ouvert}
            aria-controls="contenu-filtre"
            onClick={() => setOuvert((o) => !o)}
          >
            {ouvert ? "Masquer le filtre d'apprentissage" : "Filtre d'apprentissage"}
          </button>
        </div>
        {ouvert && (
          <div id="contenu-filtre" className="contenu-filtre">
            <ModeleML instrument={instrument} config={config} />
          </div>
        )}
      </section>
    </>
  );
}
