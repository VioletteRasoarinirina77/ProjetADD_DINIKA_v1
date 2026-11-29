import { api } from "../api";
import { LIBELLE_NIVEAU, NON_DISPONIBLE, dateHeure, dollars, nombre, niveauxDisponibles, pourcentage } from "../format";
import { useDonnees } from "../useDonnees";
import CalculRisque from "./CalculRisque";
import { Carte, Chargement, Erreur } from "./Etat";

// Panneau risque D7 : Signal quantitatif v1.2 (D2 + D3 + D4) et alertes de risque.
export default function PanneauRisque({ instrument, config }) {
  const signal = useDonnees(() => api.signal(instrument), [instrument]);
  const alertes = useDonnees(() => api.alertes(instrument), [instrument]);

  if (signal.chargement) return <Chargement texte="Chargement du signal quantitatif…" />;
  if (signal.erreur) return <Erreur erreur={signal.erreur} />;
  const s = signal.donnees;
  const niveaux = niveauxDisponibles(s);
  const listeAlertes = alertes.donnees?.[0]?.alertes ?? [];

  return (
    <section aria-label="Panneau risque">
      <h2>
        Signal du {new Date(s.timestamp).toLocaleDateString("fr-FR", { timeZone: "UTC" })} — contrat v
        {s.version_contrat}
      </h2>
      <div className="grille">
        <Carte
          titre="Signal d'entrée"
          valeur={s.signal_entree === null ? NON_DISPONIBLE : s.signal_entree ? "Croisement haussier" : "Aucun"}
          detail="« Aucun » ne veut pas dire « vendre »"
        />
        <Carte
          titre="Niveau de risque"
          valeur={s.niveau_risque ? LIBELLE_NIVEAU[s.niveau_risque] : NON_DISPONIBLE}
          detail={
            s.evaluation_risque
              ? `ATR ${nombre(s.evaluation_risque.atr_pourcentage)} % du prix, percentile ${pourcentage(
                  s.evaluation_risque.percentile_volatilite,
                  0,
                )}`
              : null
          }
        />
        <Carte titre="Taille recommandée" valeur={`${s.risque.taille_position_recommandee} contrat(s)`}
          detail={`Risque engagé : ${pourcentage(s.risque.pourcentage_risque_engage, 2)} du capital`} />
        <Carte titre="Stop-loss" valeur={niveaux ? nombre(s.risque.stop_loss) : NON_DISPONIBLE} />
        <Carte titre="Take-profit" valeur={niveaux ? nombre(s.risque.take_profit) : NON_DISPONIBLE} />
        <Carte titre="Capital virtuel" valeur={dollars(s.risque.capital_virtuel)} />
        <Carte titre="RSI-14" valeur={nombre(s.indicateurs.rsi_14, 1)} />
        <Carte titre="ATR-14" valeur={nombre(s.indicateurs.atr_14)} />
        <Carte
          titre="Taux de réussite historique"
          valeur={pourcentage(s.taux_reussite_historique)}
          detail={s.protocole_backtest ?? "aucun protocole"}
        />
      </div>
      <p className="note">
        Taux calculé le {dateHeure(s.date_calcul_taux_reussite)} : résultat historique hors échantillon, jamais une
        probabilité de gain.
      </p>
      <CalculRisque instrument={instrument} config={config} />
      <h3>Contrat et règles de risque</h3>
      <div className="grille">
        <Carte titre="Multiplicateur" valeur={`${nombre(config.multiplicateur_contrat, 0)} $ par point`} />
        <Carte
          titre="Tick"
          valeur={config.taille_tick === null ? NON_DISPONIBLE : `${nombre(config.taille_tick)} point`}
          detail={
            config.taille_tick === null
              ? null
              : `${nombre(config.taille_tick * config.multiplicateur_contrat)} $ par contrat ; stop arrondi au tick`
          }
        />
        <Carte titre="Commission" valeur={`${dollars(config.commission_par_contrat_dollars)} par contrat`} />
        <Carte titre="Risque par trade" valeur={pourcentage(config.pourcentage_risque_par_trade, 0)} />
        <Carte
          titre="Stop"
          valeur={`${nombre(config.multiplicateur_atr_stop, 1)} × ATR`}
          detail="valeur par défaut ; calibrée sur TRAIN dans le walk-forward"
        />
        <Carte titre="Gain visé" valeur={`${nombre(config.ratio_risque_gain, 1)} × la distance du stop`} />
      </div>
      <h3>Alertes</h3>
      {alertes.chargement && <Chargement texte="Calcul des alertes…" />}
      <Erreur erreur={alertes.erreur} />
      {!alertes.chargement && !alertes.erreur && listeAlertes.length === 0 && <p>Aucune alerte.</p>}
      {listeAlertes.map((a) => (
        <p key={a.code} className={`alerte ${a.niveau}`}>
          {a.message}
        </p>
      ))}
    </section>
  );
}
