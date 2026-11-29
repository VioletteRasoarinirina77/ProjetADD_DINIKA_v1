// Accès à l'API FastAPI de la piste Quant (main.py). Adresse : VITE_API_URL, par défaut le service local.
export const URL_API = import.meta.env.VITE_API_URL ?? "http://localhost:8002";

export class ErreurApi extends Error {
  constructor(statut, detail) {
    super(detail);
    this.statut = statut;
  }
}

async function appeler(chemin, options = {}) {
  let reponse;
  try {
    reponse = await fetch(`${URL_API}${chemin}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new ErreurApi(0, `Service quantitatif injoignable (${URL_API}). Est-il démarré ?`);
  }
  const corps = await reponse.json().catch(() => null);
  if (!reponse.ok) {
    const detail = corps?.detail;
    throw new ErreurApi(reponse.status, typeof detail === "string" ? detail : `Erreur ${reponse.status}`);
  }
  return corps;
}

export const api = {
  sante: () => appeler("/health"),
  instruments: () => appeler("/instruments"),
  tableauDeBord: (id) => appeler(`/dashboard/${id}`),
  signal: (id) => appeler(`/signal/${id}`),
  alertes: (id) => appeler(`/risque/alertes?instruments=${id}`),
  positionRisque: (id, capital) => appeler(`/risque/${id}/position?capital_virtuel=${capital}`),
  bougies: (id, horizon) => appeler(`/bougies/${id}?horizon=${horizon}`),
  indicateurs: (id, horizon) => appeler(`/indicateurs/${id}?horizon=${horizon}`),
  lancerBacktest: (demande) => appeler("/backtest", { method: "POST", body: JSON.stringify(demande) }),
  performance: () => appeler("/simulation/performance"),
  journal: (id, limite = 200) => appeler(`/simulation/journal?instrument=${id}&limite=${limite}`),
  decision: (decision) => appeler("/simulation/decision", { method: "POST", body: JSON.stringify(decision) }),
  signalFusionne: (id) => appeler(`/simulation/signal-fusionne/${id}`),
  appliquerSignalFusionne: (id) => appeler(`/simulation/decision-fusionnee/${id}`, { method: "POST" }),
  campagne: (id, taille) => appeler(`/simulation/hors-echantillon/${id}?taille=${taille}`),
  evaluationMl: (id) => appeler(`/ml/evaluation/${id}`),
  historiqueResume: () => appeler("/historique/resume"),
  historiqueBacktests: (id) => appeler(`/historique/backtests?instrument_id=${id}&limite=20`),
  historiqueTrades: (idBacktest) => appeler(`/historique/backtests/${idBacktest}/trades`),
  historiqueSignaux: (id) => appeler(`/historique/signaux/${id}?limite=20`),
  historiqueSimulation: (id) => appeler(`/historique/simulation?instrument_id=${id}&limite=50`),
  etatFlux: (id) => appeler(`/flux/${id}/etat`),
  demarrerFlux: (id, horizon = "1s", snapshot = 300) =>
    appeler(`/flux/${id}/demarrer?horizon=${horizon}&snapshot=${snapshot}`, { method: "POST" }),
  arreterFlux: (id) => appeler(`/flux/${id}/arreter`, { method: "POST" }),
  historiqueCampagnes: (id) => appeler(`/historique/campagnes/${id}?limite=20`),
};
