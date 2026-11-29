import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import FluxTempsReel from "../composants/FluxTempsReel";

globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// État renvoyé par GET /flux/ES/etat (forme de data/moniteur_flux.py), valeurs synthétiques.
const ETAT = {
  instrument_id: "ES",
  horizon: "1s",
  statut: "connecte",
  adresse: "ws://127.0.0.1:8765/stream/ES?horizon=1s&snapshot=300",
  signaux_suspendus: false,
  source: "databento_replay",
  libelle_source: "Rejeu de données réelles passées : pas des cotations en direct",
  donnees_en_direct: false,
  sources: { databento_replay: 2 },
  compteurs: {
    instantane: 1, direct: 1, doublons_ignores: 3, en_retard_ignorees: 0, hors_contrat: 0,
    revisions: 0, alertes: 0, battements: 4, erreurs_serveur: 0, reconnexions: 0,
  },
  derniere_barre: { timestamp: "2026-10-21T13:30:01+00:00", close: 7778.5, volume: 868, source: "databento_replay" },
  secondes_depuis_derniere_reception: 0.4,
  dernier_battement: "2026-11-06T12:00:05+00:00",
  derniere_alerte: null,
  indicateurs: { sma_20: null, ema_20: null, rsi_14: null, macd: null, macd_signal: null, atr_14: null },
  points: [
    { timestamp: "2026-10-21T13:30:00+00:00", close: 7779.25, sma_20: null, ema_20: null, rsi_14: null },
    { timestamp: "2026-10-21T13:30:01+00:00", close: 7778.5, sma_20: null, ema_20: null, rsi_14: null },
  ],
  journal: [{ horodatage: "2026-11-06T12:00:00+00:00", type: "instantane", detail: "Instantané reçu : 1 barre(s)" }],
};

function repondre(statut, corps) {
  return Promise.resolve({ ok: statut < 400, status: statut, json: () => Promise.resolve(corps) });
}

afterEach(() => vi.restoreAllMocks());

describe("Flux temps réel", () => {
  it("invite à démarrer l'écoute tant qu'aucun flux n'existe", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => repondre(404, { detail: "Aucun flux" }));
    render(<FluxTempsReel instrument="ES" />);
    expect(await screen.findByText(/L'écoute n'est pas démarrée/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Démarrer l'écoute" })).toBeTruthy();
  });

  it("affiche la provenance du rejeu, la dernière barre et les contrôles après démarrage", async () => {
    let demarre = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, options) => {
      if (url.includes("/demarrer")) {
        demarre = true;
        return repondre(200, ETAT);
      }
      return demarre ? repondre(200, ETAT) : repondre(404, { detail: "Aucun flux" });
    });
    render(<FluxTempsReel instrument="ES" />);
    fireEvent.click(await screen.findByRole("button", { name: "Démarrer l'écoute" }));
    expect(await screen.findByText(/pas des cotations en direct/)).toBeTruthy();
    expect(screen.getByText("Connecté au flux Data")).toBeTruthy();
    expect(screen.getByText("7 778,50")).toBeTruthy();
    expect(screen.getByText("Doublons ignorés")).toBeTruthy();
    // Valeurs indisponibles en chauffe : « non disponible », jamais 0.
    expect(screen.getAllByText("non disponible").length).toBeGreaterThan(0);
  });

  it("signale la suspension des signaux pendant un silence du flux", async () => {
    const silence = { ...ETAT, statut: "silence", signaux_suspendus: true };
    vi.spyOn(globalThis, "fetch").mockImplementation(() => repondre(200, silence));
    render(<FluxTempsReel instrument="ES" />);
    expect(await screen.findByText("Silence du flux : signaux suspendus")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toMatch(/aucun signal n'est produit/);
  });
});
