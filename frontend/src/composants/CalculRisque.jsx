import { useState } from "react";
import { api } from "../api";
import { dollars, nombre, pourcentage } from "../format";
import { useDonnees } from "../useDonnees";
import { Chargement, Erreur } from "./Etat";

// Calcul D4 détaillé, avec les valeurs renvoyées par le moteur (GET /risque/{id}/position) pour le capital saisi.
export default function CalculRisque({ instrument, config }) {
  const [saisie, setSaisie] = useState(config.capital_virtuel_defaut);
  const [capital, setCapital] = useState(config.capital_virtuel_defaut);
  const position = useDonnees(() => api.positionRisque(instrument, capital), [instrument, capital]);

  const p = position.donnees;
  const r = p?.risque;
  const taillePossible = r && r.taille_position_recommandee > 0;
  const distance = taillePossible ? p.prix_reference - r.stop_loss : null;
  const perteContrat = distance === null ? null : distance * config.multiplicateur_contrat;
  const budget = capital * config.pourcentage_risque_par_trade;
  const tailleBudget = perteContrat === null ? null : Math.floor(budget / perteContrat);
  const plafonne = tailleBudget !== null && tailleBudget > r.taille_position_recommandee;

  return (
    <div className="panneau">
      <h3>Comment la taille de position est calculée</h3>
      <form
        className="formulaire"
        onSubmit={(e) => {
          e.preventDefault();
          setCapital(saisie);
        }}
      >
        <label>
          Capital virtuel ($)
          <input type="number" min="1" value={saisie} onChange={(e) => setSaisie(Number(e.target.value))} />
        </label>
        <button type="submit">Recalculer</button>
      </form>
      {position.chargement && <Chargement texte="Calcul D4…" />}
      <Erreur erreur={position.erreur} />
      {p && !taillePossible && (
        <p className="alerte avertissement">
          Avec ce capital, un seul contrat dépasserait le risque autorisé : le moteur n'ouvre aucune position.
        </p>
      )}
      {taillePossible && (
        <ol className="etapes-calcul">
          <li>
            <span>Budget de risque</span>
            <span>
              {dollars(capital)} × {pourcentage(config.pourcentage_risque_par_trade, 0)} = <strong>{dollars(budget)}</strong>
            </span>
          </li>
          <li>
            <span>Distance du stop, arrondie au tick</span>
            <span>
              {nombre(p.prix_reference)} − {nombre(r.stop_loss)} = <strong>{nombre(distance)} points</strong>
            </span>
          </li>
          <li>
            <span>Perte possible par contrat</span>
            <span>
              {nombre(distance)} × {nombre(config.multiplicateur_contrat, 0)} $ = <strong>{nombre(perteContrat)} $</strong>
            </span>
          </li>
          <li>
            <span>Taille retenue, en contrats entiers</span>
            <span>
              {dollars(budget)} ÷ {nombre(perteContrat)} $ →{" "}
              <strong>{r.taille_position_recommandee} contrat(s)</strong>
            </span>
          </li>
          <li>
            <span>Risque réellement engagé</span>
            <span>
              <strong>{dollars(r.taille_position_recommandee * perteContrat)}</strong>, soit{" "}
              {pourcentage(r.pourcentage_risque_engage, 2)} du capital
            </span>
          </li>
          <li>
            <span>Objectif de gain</span>
            <span>
              {nombre(p.prix_reference)} + {nombre(config.ratio_risque_gain, 1)} × la distance ={" "}
              <strong>{nombre(r.take_profit)}</strong>
            </span>
          </li>
        </ol>
      )}
      {plafonne && <p className="alerte info">Le plafond d'exposition du moteur réduit la taille calculée par le budget seul.</p>}
    </div>
  );
}
