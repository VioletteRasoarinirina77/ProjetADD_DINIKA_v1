import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App, { BANDEAU } from "../App";
import Parcours from "../composants/Parcours";
import { bornesPrix, etatRejeu } from "../rejeu";

// jsdom ne fournit pas ResizeObserver, utilisé par les graphiques Recharts.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Signal réel de la forme du contrat v1.2.0 (valeurs abrégées).
const SIGNAL = {
  version_contrat: "1.2.0",
  instrument_id: "ES",
  timestamp: "2026-09-13T00:00:00Z",
  indicateurs: { rsi_14: 43.43, atr_14: 61.65 },
  risque: {
    taille_position_recommandee: 2,
    stop_loss: 7461.25,
    take_profit: 7924,
    capital_virtuel: 2000000,
    pourcentage_risque_engage: 0.0077,
  },
  signal_entree: false,
  validation: {
    sharpe: 0.602,
    drawdown_max: 0.064,
    taux_reussite: 0.453,
    nb_trades: 86,
    protocole: { taille_train: 250, taille_test: 60, nb_fenetres: 71 },
  },
  taux_reussite_historique: 0.453,
  niveau_risque: "faible",
  evaluation_risque: { atr_pourcentage: 0.8095, percentile_volatilite: 0.12 },
  protocole_backtest: "walk-forward glissant 250/60, 71 fenêtres, TEST du 2012-12-17 au 2026-09-10",
  date_calcul_taux_reussite: "2026-10-27T03:00:00Z",
};

// Forme de GET /instruments (config/instruments.py).
const INSTRUMENTS = [
  {
    instrument_id: "GOLD",
    libelle: "Or — COMEX GC (synthétique)",
    origine_donnees: "synthetique",
    disponible: false,
    multiplicateur_contrat: 100,
    taille_tick: 0.1,
    commission_par_contrat_dollars: 0,
    capital_virtuel_defaut: 10000,
    pourcentage_risque_par_trade: 0.01,
    multiplicateur_atr_stop: 2,
    ratio_risque_gain: 2,
    taille_train_reference: 250,
    taille_test_reference: 60,
  },
  {
    instrument_id: "ES",
    libelle: "E-mini S&P 500 — CME",
    origine_donnees: "reel_gele",
    disponible: true,
    multiplicateur_contrat: 50,
    taille_tick: 0.25,
    commission_par_contrat_dollars: 5,
    capital_virtuel_defaut: 2000000,
    pourcentage_risque_par_trade: 0.01,
    multiplicateur_atr_stop: 2.5,
    ratio_risque_gain: 2,
    taille_train_reference: 250,
    taille_test_reference: 60,
  },
];

const FUSION = {
  signal_id: "b3c1e2a0-7d4f-4c8e-9a11-5f0d2c6b8e31",
  decision: "attendre",
  conviction: null,
  mode_fusion: "technique_seule",
  explication: "Attente : pas de nouveau croisement haussier (Piste IA non connectée).",
  facteurs: [
    { source: "quant", libelle: "Aucun nouveau croisement", effet: "neutre" },
    { source: "sentiment", libelle: "Piste IA non connectée", effet: "non_disponible" },
  ],
  sentiment: null,
};

const PERFORMANCE = {
  capital_initial: 2000000,
  capital: 2012500,
  pnl_dollars: 12500,
  nb_trades: 1,
  taux_reussite: 1,
  positions_ouvertes: [],
  ordres_en_attente: [],
  courbe_capital: [2000000, 2012500],
};

const TABLEAU = {
  instrument_id: "ES",
  genere_le: "2026-10-30T09:00:00Z",
  duree_calcul_secondes: 0.42,
  bandeau_avertissement: "Outil d'aide à la décision",
  libelle_origine: "Données réelles gelées (pack Piste Data, SHA-256 vérifié)",
  provenance: { dataset_version: "1.2", sha256: "a".repeat(64), integrite_verifiee: true },
  stockage: "ok",
  bougies: [
    { timestamp: "2026-09-12T00:00:00Z", open: 7600, high: 7620, low: 7590, close: 7600, volume: 1000 },
    { timestamp: "2026-09-13T00:00:00Z", open: 7600, high: 7630, low: 7595, close: 7615.5, volume: 1200 },
  ],
  signal: SIGNAL,
  alertes: [{ niveau: "info", code: "peu_de_trades", message: "Seulement 13 trades sur les 1000 bougies analysées" }],
  decision: FUSION,
  simulation: PERFORMANCE,
};

const CAMPAGNE = {
  instrument_id: "ES",
  capital_initial: 2000000,
  capital_final: 2025400,
  debut_zone_hors_echantillon: "2025-09-15T00:00:00Z",
  multiplicateur_atr_utilise: 2.5,
  nb_trades: 1,
  taux_reussite: 1,
  rendement: 0.0127,
  drawdown_max: 0,
  provenance: { dataset_version: "1.2" },
  avertissement: "Résultat historique hors-échantillon.",
  journal: [
    {
      entree_ts: "2025-10-01T00:00:00Z",
      sortie_ts: "2025-11-01T00:00:00Z",
      prix_entree: 6800,
      prix_sortie: 7050,
      stop_loss: 6675,
      take_profit: 7050,
      taille_position: 2,
      pnl_dollars: 25400,
      capital_apres: 2025400,
      motif_sortie: "take_profit",
    },
  ],
};

const JOURNAL = [
  {
    horodatage: "2026-10-30T08:00:00Z",
    type: "decision",
    instrument_id: "ES",
    details: { decision: "attendre", source: "quant", mode_fusion: "technique_seule", ordre_accepte: false },
  },
  { horodatage: "2026-10-30T08:00:01Z", type: "ordre_ignore", instrument_id: "ES", details: { motif: "atr_indisponible" } },
  {
    horodatage: "2026-10-30T08:00:02Z",
    type: "entree",
    instrument_id: "ES",
    details: { taille: 2, prix_entree: 7615.5 },
  },
  {
    horodatage: "2026-10-30T08:00:03Z",
    type: "sortie",
    instrument_id: "ES",
    details: { motif_sortie: "take_profit", prix_sortie: 7924, pnl_dollars: 30000 },
  },
];

const BOUGIES_ZONE = [
  ["2025-09-15", 6750],
  ["2025-10-01", 6800],
  ["2025-10-15", 6900],
  ["2025-11-01", 7050],
  ["2025-11-02", 7060],
].map(([jour, close]) => ({ timestamp: `${jour}T00:00:00Z`, close }));

const POSITION = {
  instrument_id: "ES",
  timestamp: "2026-09-13T00:00:00Z",
  prix_reference: 7615.5,
  risque: { ...SIGNAL.risque },
};

const BASE = {
  "/health": [200, { statut: "ok", version: "1.0.0", stockage: "ok" }],
  "/instruments": [200, INSTRUMENTS],
  "/dashboard/ES": [200, TABLEAU],
  "/signal/ES": [200, SIGNAL],
  "/risque/alertes": [200, [{ alertes: [] }]],
  "/simulation/performance": [200, PERFORMANCE],
  "/simulation/journal": [200, JOURNAL],
  "/simulation/signal-fusionne/ES": [200, FUSION],
  "/simulation/hors-echantillon/ES": [200, CAMPAGNE],
  "/bougies/ES": [200, BOUGIES_ZONE],
  "/risque/ES/position": [200, POSITION],
};

function simulerApi(reponses = {}) {
  globalThis.fetch = vi.fn(async (url) => {
    const chemin = new URL(url).pathname;
    const [statut, corps] = { ...BASE, ...reponses }[chemin] ?? [404, { detail: "inconnu" }];
    return { ok: statut < 400, status: statut, json: async () => corps };
  });
}

// Navigation par la barre latérale de l'espace Trader.
async function ouvrirOnglet(nom) {
  const barre = await screen.findByRole("navigation", { name: "Espace Trader" });
  fireEvent.click(within(barre).getByRole("link", { name: nom }));
}

// D2, D3, D4 : rubrique « Piste quantitative » de la barre latérale, puis l'onglet de la dimension.
async function ouvrirDimension(nom) {
  await ouvrirOnglet(/Piste QUANTITATIF/);
  fireEvent.click(await screen.findByRole("tab", { name: nom }));
}

afterEach(() => {
  vi.restoreAllMocks();
  window.location.hash = "";
});

describe("tableau de bord D7", () => {
  beforeEach(() => {
    window.location.hash = "tableau";
  });

  it("assemble marché, risque, décision, alertes et simulation", async () => {
    simulerApi();
    render(<App />);
    expect(screen.getByRole("note").textContent).toBe(BANDEAU);
    expect(await screen.findByLabelText("Panneau marché")).toBeTruthy();
    const risque = screen.getByLabelText("Panneau risque");
    expect(within(risque).getByText("2 contrat(s)")).toBeTruthy();
    expect(within(risque).getByText(/walk-forward glissant 250\/60/)).toBeTruthy();
    const decision = screen.getByLabelText("Panneau décision et sentiment");
    expect(within(decision).getByText("Attendre")).toBeTruthy();
    expect(within(decision).getByText("IA indisponible : technique seule")).toBeTruthy();
    expect(screen.getByText(/Seulement 13 trades/)).toBeTruthy();
    expect(screen.getByText(/calculé en 0,42 s/)).toBeTruthy();
  });

  it("n'affiche pas l'état des services quand tout fonctionne", async () => {
    simulerApi();
    render(<App />);
    expect(await screen.findByLabelText("Panneau marché")).toBeTruthy();
    expect(screen.queryByText(/API v1\.0\.0/)).toBeNull();
    expect(screen.queryByText(/PostgreSQL : connecté/)).toBeNull();
  });

  it("signale une base injoignable sans bloquer la page", async () => {
    simulerApi({ "/health": [200, { statut: "ok", version: "1.0.0", stockage: "injoignable" }] });
    render(<App />);
    expect(await screen.findByText("Historique PostgreSQL injoignable")).toBeTruthy();
    expect(await screen.findByLabelText("Panneau marché")).toBeTruthy();
  });

  it("affiche le sentiment quand la piste IA le fournit", async () => {
    const decision = {
      ...FUSION,
      decision: "entrer",
      conviction: "forte",
      mode_fusion: "complet",
      sentiment: { label: "positif", confiance: 0.87, nb_actualites: 3 },
    };
    simulerApi({ "/dashboard/ES": [200, { ...TABLEAU, decision, alertes: [] }] });
    render(<App />);
    expect(await screen.findByText(/Sentiment positif, confiance 87/)).toBeTruthy();
    expect(screen.getByText("fusion complète")).toBeTruthy();
    expect(screen.getByText("Aucune alerte de risque.")).toBeTruthy();
  });

  it("n'affiche jamais 0 à la place d'une valeur absente", async () => {
    const signal = { ...SIGNAL, niveau_risque: null, taux_reussite_historique: null };
    simulerApi({ "/dashboard/ES": [200, { ...TABLEAU, signal }] });
    render(<App />);
    const risque = await screen.findByLabelText("Panneau risque");
    expect(within(risque).getAllByText("non disponible").length).toBe(2);
  });

  it("signale un service injoignable", async () => {
    globalThis.fetch = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toContain("injoignable");
    expect(await screen.findByText("Service quantitatif injoignable")).toBeTruthy();
  });

  it("propose les instruments de la configuration et désactive un instrument synthétique", async () => {
    simulerApi();
    render(<App />);
    const es = await screen.findByRole("option", { name: "ES — E-mini S&P 500 — CME" });
    expect(es.selected).toBe(true);
    expect(screen.getByRole("option", { name: /GOLD .* non autorisé/ }).disabled).toBe(true);
  });
});

describe("paper-trading D8", () => {
  it("affiche la décision proposée, le journal et les libellés lisibles", async () => {
    simulerApi();
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    expect(await screen.findByText(/Attente : pas de nouveau croisement/)).toBeTruthy();
    expect(await screen.findByText("motif : ATR indisponible")).toBeTruthy();
    expect(screen.getByText("2 contrat(s) à 7 615,50".replace(" ", " "))).toBeTruthy();
    expect(screen.getByText(/Take-profit à 7/)).toBeTruthy();
  });

  it("applique le signal fusionné puis actualise le journal", async () => {
    simulerApi({ "/simulation/decision-fusionnee/ES": [200, JOURNAL[0]] });
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    fireEvent.click(await screen.findByRole("button", { name: "Appliquer cette décision" }));
    await vi.waitFor(() => {
      const appels = globalThis.fetch.mock.calls.map(([url]) => new URL(url).pathname);
      expect(appels).toContain("/simulation/decision-fusionnee/ES");
      expect(appels.filter((c) => c === "/simulation/journal").length).toBeGreaterThan(1);
    });
  });

  it("trace une attente manuelle avec la source quant", async () => {
    simulerApi({ "/simulation/decision": [200, JOURNAL[0]] });
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    fireEvent.click(await screen.findByRole("button", { name: "Tracer « attendre »" }));
    await vi.waitFor(() => {
      const appel = globalThis.fetch.mock.calls.find(([url]) => url.endsWith("/simulation/decision"));
      expect(JSON.parse(appel[1].body)).toMatchObject({ decision: "attendre", source: "quant" });
    });
  });

  it("explique qu'un ordre attend une nouvelle bougie sur des données gelées", async () => {
    const ordre = { instrument_id: "ES", atr: 61.65, decision_ts: "2026-09-13T00:00:00+00:00" };
    simulerApi({ "/simulation/performance": [200, { ...PERFORMANCE, ordres_en_attente: [ordre] }] });
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    expect(await screen.findByText(/en attente de la bougie suivante/)).toBeTruthy();
    expect(screen.getByText(/données du pack sont gelées/)).toBeTruthy();
  });

  it("détaille une position ouverte", async () => {
    const position = {
      instrument_id: "ES",
      taille: 2,
      prix_entree: 7615.5,
      stop_loss: 7461.25,
      take_profit: 7924,
      exposition_dollars: 761550,
    };
    simulerApi({ "/simulation/performance": [200, { ...PERFORMANCE, positions_ouvertes: [position] }] });
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    expect(await screen.findByText(/stop 7.461,25/)).toBeTruthy();
  });

  it("présente la campagne hors-échantillon et son avertissement", async () => {
    simulerApi();
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    expect(await screen.findByText("1,27 %")).toBeTruthy();
    expect(screen.getByText("2,5 × ATR")).toBeTruthy();
    expect(screen.getByText(/Résultat historique hors-échantillon/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Bougies hors-échantillon"), { target: { value: "500" } });
    fireEvent.click(screen.getByRole("button", { name: "Rejouer" }));
    await vi.waitFor(() => {
      expect(globalThis.fetch.mock.calls.some(([url]) => url.includes("taille=500"))).toBe(true);
    });
  });

  it("dit que le journal est vide", async () => {
    simulerApi({ "/simulation/journal": [200, []] });
    render(<App />);
    await ouvrirOnglet(/Paper Trading/);
    expect(await screen.findByText("Le journal est vide.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Exporter en CSV" }).disabled).toBe(true);
  });
});

describe("autres onglets", () => {
  it("affiche le tick et les règles de risque lus dans la configuration", async () => {
    simulerApi();
    render(<App />);
    await ouvrirDimension(/Gestion du risque/);
    expect(await screen.findByText("0,25 point")).toBeTruthy();
    expect(screen.getByText("12,50 $ par contrat ; stop arrondi au tick")).toBeTruthy();
    expect(screen.getByText("2,5 × ATR")).toBeTruthy();
    expect(await screen.findByText("Aucune alerte.")).toBeTruthy();
  });

  it("préremplit le backtest avec le protocole et le capital de l'instrument", async () => {
    simulerApi();
    render(<App />);
    await ouvrirDimension(/Backtest walk-forward/);
    expect(screen.getByLabelText("Fenêtre d'apprentissage (bougies)").value).toBe("250");
    expect(screen.getByLabelText("Fenêtre de test (bougies)").value).toBe("60");
    expect(screen.getByLabelText("Capital virtuel ($)").value).toBe("2000000");
  });

  it("explique comment démarrer la base quand PostgreSQL n'est pas configuré", async () => {
    simulerApi({ "/historique/resume": [503, { detail: "Stockage PostgreSQL non configuré." }] });
    render(<App />);
    await ouvrirOnglet(/^Historique/);
    expect(await screen.findByText(/docker compose up -d base-quant/)).toBeTruthy();
  });

  it("montre le contenu de la base et les trades d'un backtest", async () => {
    simulerApi({
      "/historique/resume": [200, { backtests: 1, campagnes_simulation: 1 }],
      "/historique/backtests": [
        200,
        [
          {
            id_backtest: "abc",
            cree_le: "2026-10-30T08:00:00Z",
            taille_train: 250,
            taille_test: 60,
            debut_test: "2012-12-17T00:00:00Z",
            fin_test: "2026-09-10T00:00:00Z",
            dataset_version: "1.2",
            nb_trades: 86,
            taux_reussite: 0.453,
            sharpe: 0.602,
            drawdown_max: 0.064,
          },
        ],
      ],
      "/historique/backtests/abc/trades": [
        200,
        [
          {
            numero: 1,
            entree_ts: "2013-01-02T00:00:00Z",
            sortie_ts: "2013-02-02T00:00:00Z",
            taille: 4,
            motif_sortie: "stop",
            pnl_dollars: -20000,
          },
        ],
      ],
      "/historique/campagnes/ES": [
        200,
        [
          {
            id: 1,
            cree_le: "2026-10-30T08:00:00Z",
            taille_hors_echantillon: 250,
            debut_zone: "2025-09-15T00:00:00Z",
            nb_trades: 2,
            capital_initial: 2000000,
            capital_final: 2025400,
            multiplicateur_atr: 2.5,
            dataset_version: "1.2",
          },
        ],
      ],
      "/historique/signaux/ES": [200, []],
      "/historique/simulation": [200, [{ id: 7, horodatage: "2026-10-30T08:00:00Z", type: "entree", instrument_id: "ES" }]],
    });
    render(<App />);
    await ouvrirOnglet(/^Historique/);
    expect(await screen.findByText("Campagnes D8")).toBeTruthy();
    expect(await screen.findByText("0,602")).toBeTruthy();
    expect(await screen.findByText(/250 bougies depuis le/)).toBeTruthy();
    expect(await screen.findByText("Entrée")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Voir les trades" }));
    expect(await screen.findByText("Trades du backtest sélectionné (1)")).toBeTruthy();
  });
});

describe("démonstration", () => {
  // Le parcours n'est plus dans la navigation (JT-061) ; le composant reste testé seul.
  const ES = () => INSTRUMENTS.find((i) => i.instrument_id === "ES");

  it("guide de la donnée à la simulation avec les valeurs du moteur", async () => {
    simulerApi();
    render(<Parcours instrument="ES" config={ES()} surOnglet={() => {}} />);
    expect(await screen.findByText("Étape 1 sur 6 : Données contrôlées")).toBeTruthy();
    expect(screen.getByText("v1.2")).toBeTruthy();
    expect(screen.getByText(/Un seul instrument réel/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Étape suivante" }));
    expect(screen.getByText("Étape 2 sur 6 : Indicateurs et signal")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Étape suivante" }));
    expect(screen.getByRole("img", { name: /Walk-forward : apprentissage sur 250 bougies/ })).toBeTruthy();
    expect(screen.getByText("0,602")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /D8.*Paper-trading/ }));
    expect(await screen.findByText("1,27 %")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Étape suivante" }).disabled).toBe(true);
  });

  it("ouvre le détail de l'étape demandée", async () => {
    simulerApi();
    const surOnglet = vi.fn();
    render(<Parcours instrument="ES" config={ES()} surOnglet={surOnglet} />);
    fireEvent.click(await screen.findByRole("button", { name: /D4.*Gestion du risque/ }));
    fireEvent.click(screen.getByRole("button", { name: "Voir le détail" }));
    expect(surOnglet).toHaveBeenCalledWith("risque");
  });

  it("n'est plus proposé dans la piste quantitative", async () => {
    simulerApi();
    window.location.hash = "parcours";
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Tableau de bord (D7)" })).toBeTruthy();
    expect(screen.queryByText(/Vue d'ensemble/)).toBeNull();
  });

  it("détaille le calcul de la taille et le refait pour un autre capital", async () => {
    simulerApi();
    window.location.hash = "risque";
    render(<App />);
    expect(await screen.findByText("154,25 points")).toBeTruthy();
    expect(screen.getByText(/^7.712,50 .$/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Capital virtuel ($)"), { target: { value: "500000" } });
    fireEvent.click(screen.getByRole("button", { name: "Recalculer" }));
    await vi.waitFor(() => {
      expect(globalThis.fetch.mock.calls.some(([url]) => url.includes("capital_virtuel=500000"))).toBe(true);
    });
  });

  it("explique pourquoi aucune position n'est possible avec un capital trop faible", async () => {
    const position = { ...POSITION, risque: { ...POSITION.risque, taille_position_recommandee: 0 } };
    simulerApi({ "/risque/ES/position": [200, position] });
    window.location.hash = "risque";
    render(<App />);
    expect(await screen.findByText(/le moteur n'ouvre aucune position/)).toBeTruthy();
  });

  it("rejoue la campagne bougie par bougie sans montrer le trade avant son entrée", async () => {
    simulerApi();
    window.location.hash = "simulation";
    render(<App />);
    const rejeu = await screen.findByLabelText("Rejeu de la campagne");
    expect(within(rejeu).getByText("bougie 1 sur 5")).toBeTruthy();
    expect(within(rejeu).getByText("Aucune")).toBeTruthy();
    fireEvent.click(within(rejeu).getByRole("button", { name: "Bougie suivante" }));
    expect(within(rejeu).getByText("bougie 2 sur 5")).toBeTruthy();
    expect(within(rejeu).getByText("2 contrat(s)")).toBeTruthy();
    expect(within(rejeu).getByText(/stop 6.675,00/)).toBeTruthy();
    fireEvent.change(within(rejeu).getByLabelText("Position dans le rejeu"), { target: { value: "4" } });
    expect(within(rejeu).getByText("1 sur 1")).toBeTruthy();
    expect(within(rejeu).getByText(/Take-profit à 7.050,00/)).toBeTruthy();
    expect(within(rejeu).getByRole("button", { name: "Lecture" }).disabled).toBe(true);
    fireEvent.click(within(rejeu).getByRole("button", { name: "Recommencer" }));
    expect(within(rejeu).getByText("bougie 1 sur 5")).toBeTruthy();
  });

  it("met à jour le schéma et compare les trois protocoles", async () => {
    const reponse = { resultat: { nb_trades: 86, taux_reussite: 0.453, sharpe: 0.602, drawdown_max: 0.064 } };
    simulerApi({ "/backtest": [201, reponse] });
    window.location.hash = "backtest";
    render(<App />);
    await screen.findByLabelText("Fenêtre de test (bougies)");
    fireEvent.change(screen.getByLabelText("Fenêtre de test (bougies)"), { target: { value: "20" } });
    expect(screen.getByRole("img", { name: /test sur les 20 suivantes/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Comparer les trois protocoles" }));
    expect(await screen.findByText("500 / 120")).toBeTruthy();
    expect(screen.getByText("60 / 20")).toBeTruthy();
  });

  it("montre les valeurs courantes des indicateurs", async () => {
    const bougies = [{ timestamp: "2026-09-13T00:00:00Z", close: 7615.5 }];
    const indicateurs = [{ timestamp: "2026-09-13T00:00:00Z", sma_20: 7500, ema_20: 7550, rsi_14: 55 }];
    simulerApi({ "/bougies/ES": [200, bougies], "/indicateurs/ES": [200, indicateurs] });
    window.location.hash = "indicateurs";
    render(<App />);
    expect(await screen.findByText("clôture au-dessus de la moyenne")).toBeTruthy();
  });
});

describe("rejeu", () => {
  const bougies = [
    { timestamp: "2026-01-01T00:00:00Z", close: 6800 },
    { timestamp: "2026-01-02T00:00:00Z", close: 6900 },
    { timestamp: "2026-01-03T00:00:00Z", close: 7000 },
  ];
  const trade = {
    entree_ts: "2026-01-02T00:00:00+00:00",
    sortie_ts: "2026-01-03T00:00:00+00:00",
    prix_entree: 6880,
    prix_sortie: 7010,
    stop_loss: 6700,
    take_profit: 7060,
    capital_apres: 2010000,
  };

  it("ne connaît ni le trade ni son résultat avant leur date", () => {
    const avant = etatRejeu(bougies, [trade], 2000000, 0);
    expect(avant.ouvert).toBe(null);
    expect(avant.evenements).toEqual([]);
    expect(avant.capital).toBe(2000000);
    const pendant = etatRejeu(bougies, [trade], 2000000, 1);
    expect(pendant.ouvert).toBe(trade);
    expect(pendant.capital).toBe(2000000);
    const apres = etatRejeu(bougies, [trade], 2000000, 2);
    expect(apres.ouvert).toBe(null);
    expect(apres.capital).toBe(2010000);
    expect(apres.evenements.map((e) => e.type)).toEqual(["entree", "sortie"]);
  });

  it("graduations régulières qui englobent prix, stops et objectifs", () => {
    const graduations = bornesPrix(bougies, [trade]);
    expect(graduations[0]).toBeLessThanOrEqual(6700);
    expect(graduations[graduations.length - 1]).toBeGreaterThanOrEqual(7060);
    const ecarts = new Set(graduations.slice(1).map((g, i) => g - graduations[i]));
    expect(ecarts.size).toBe(1);
  });
});

describe("espace Trader : barre latérale et profil", () => {
  afterEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it("propose les six rubriques et ouvre le tableau de bord par défaut", async () => {
    simulerApi();
    render(<App />);
    const barre = await screen.findByRole("navigation", { name: "Espace Trader" });
    for (const nom of [/Tableau de bord/, /Paper Trading/, /Flux temps réel/, /Piste QUANTITATIF/, /^Historique/, /^Profil/]) {
      expect(within(barre).getByRole("link", { name: nom })).toBeTruthy();
    }
    for (const nom of [/Indicateurs techniques/, /Backtest walk-forward/, /Gestion du risque/]) {
      expect(within(barre).queryByRole("link", { name: nom })).toBeNull(); // plus de liens D2, D3, D4 séparés
    }
    expect(within(barre).getAllByRole("link")).toHaveLength(6);
    const quant = within(barre).getByRole("link", { name: /Piste QUANTITATIF/ });
    expect(quant.querySelector("small").textContent).toBe("D2, D3, D4");
    expect(quant.querySelector(".code-dore")).toBeNull(); // aucune dimension ouverte : rien en doré
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Tableau de bord (D7)");
    expect(within(barre).getByRole("link", { name: /Tableau de bord/ }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("note").textContent).toBe(BANDEAU);
  });

  it("range les rubriques dans l'ordre : piste quantitative, D7, D8, flux, historique, profil", async () => {
    simulerApi();
    render(<App />);
    const barre = await screen.findByRole("navigation", { name: "Espace Trader" });
    const titres = within(barre)
      .getAllByRole("link")
      .map((a) => a.querySelector(".lien-texte").firstChild.textContent.trim());
    expect(titres).toEqual(["Piste QUANTITATIF", "Tableau de bord", "Paper Trading", "Flux temps réel", "Historique", "Profil"]);
  });

  it("bascule entre mode clair et mode sombre depuis le haut de la page", async () => {
    simulerApi();
    render(<App />);
    const groupe = await screen.findByRole("group", { name: "Thème d'affichage" });
    const clair = within(groupe).getByRole("button", { name: "Clair" });
    const sombre = within(groupe).getByRole("button", { name: "Sombre" });
    expect(clair.getAttribute("aria-pressed")).toBe("true"); // appareil en mode clair (valeur de test)
    fireEvent.click(sombre);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(sombre.getAttribute("aria-pressed")).toBe("true");
    expect(clair.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(clair);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(JSON.parse(window.localStorage.getItem("dinika.preferences.v1")).theme).toBe("light");
  });

  it("présente chaque dimension de la piste quantitative avec les paramètres du moteur", async () => {
    simulerApi();
    window.location.hash = "risque";
    render(<App />);
    expect(await screen.findByRole("tab", { name: /D4.*Gestion du risque/ })).toBeTruthy();
    expect(screen.getByRole("tab", { name: /D4.*Gestion du risque/ }).getAttribute("aria-selected")).toBe("true");
    const barre = screen.getByRole("navigation", { name: "Espace Trader" });
    // Synchronisation : sous « Piste QUANTITATIF », seul « D4 » est doré…
    const codeDore = () => within(barre).getByRole("link", { name: /Piste QUANTITATIF/ }).querySelectorAll(".code-dore");
    expect([...codeDore()].map((e) => e.textContent)).toEqual(["D4"]);
    expect(screen.getByText(/Risque maximal : 1 % du capital par trade/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /D2.*Indicateurs techniques/ }));
    expect(window.location.hash).toBe("#indicateurs");
    // …et un clic dans le contenu fait passer le doré sur « D2 ».
    expect([...codeDore()].map((e) => e.textContent)).toEqual(["D2"]);
    expect(screen.getByText(/Signal : la clôture passe au-dessus de la SMA 20/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /D3.*Backtest walk-forward/ }));
    expect([...codeDore()].map((e) => e.textContent)).toEqual(["D3"]);
  });

  it("ouvre et ferme le menu sur téléphone", async () => {
    simulerApi();
    render(<App />);
    const menu = await screen.findByRole("button", { name: "Menu" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(menu);
    expect(menu.getAttribute("aria-expanded")).toBe("true");
    const barre = screen.getByRole("navigation", { name: "Espace Trader" });
    fireEvent.click(within(barre).getByRole("link", { name: /Paper Trading/ }));
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    expect(window.location.hash).toBe("#simulation");
  });

  it("garde les préférences du profil dans ce navigateur", async () => {
    simulerApi();
    window.location.hash = "profil";
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Nom affiché"), { target: { value: "Marie Violette" } });
    expect(screen.getAllByText("MV").length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText("Thème"), { target: { value: "dark" } });
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(JSON.parse(window.localStorage.getItem("dinika.preferences.v1")).nom).toBe("Marie Violette");
    expect(screen.getByText(/ne gère pas d'authentification/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Mes règles de risque" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Réinitialiser mes préférences" }));
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });
});

describe("D3 : filtre d'apprentissage dans la page du backtest", () => {
  it("n'est plus un onglet et s'ouvre par un bouton dans D3", async () => {
    simulerApi();
    window.location.hash = "backtest";
    render(<App />);
    expect(await screen.findByRole("tab", { name: /D3.*Backtest walk-forward/ })).toBeTruthy();
    expect(screen.queryByRole("tab", { name: /Filtre d'apprentissage/ })).toBeNull();
    const barre = screen.getByRole("navigation", { name: "Espace Trader" });
    expect(within(barre).queryByRole("link", { name: /Filtre d'apprentissage/ })).toBeNull();
    const appelsMl = () => globalThis.fetch.mock.calls.filter(([url]) => url.includes("/ml/evaluation/ES")).length;
    const bouton = screen.getByRole("button", { name: "Filtre d'apprentissage" });
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    expect(appelsMl()).toBe(0); // évaluation (environ 15 s) lancée seulement à la demande
    fireEvent.click(bouton);
    expect(screen.getByRole("button", { name: "Masquer le filtre d'apprentissage" }).getAttribute("aria-expanded")).toBe("true");
    expect(appelsMl()).toBe(1);
  });

  it("l'ancienne adresse #ml ouvre D3 avec le filtre affiché", async () => {
    simulerApi();
    window.location.hash = "ml";
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "D3 · Backtest walk-forward" })).toBeTruthy();
    expect(screen.getByRole("tab", { name: /D3.*Backtest walk-forward/ }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("button", { name: "Masquer le filtre d'apprentissage" })).toBeTruthy();
  });
});
