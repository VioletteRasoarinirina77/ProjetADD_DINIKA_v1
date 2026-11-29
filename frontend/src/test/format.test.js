import { describe, expect, it } from "vitest";
import { NON_DISPONIBLE, dollars, niveauxDisponibles, nombre, pourcentage } from "../format";

describe("mise en forme", () => {
  it("affiche « non disponible » pour une valeur null, jamais 0 (IA13)", () => {
    expect(nombre(null)).toBe(NON_DISPONIBLE);
    expect(pourcentage(undefined)).toBe(NON_DISPONIBLE);
    expect(dollars(null)).toBe(NON_DISPONIBLE);
    expect(nombre(0)).not.toBe(NON_DISPONIBLE);
  });

  it("formate à la française", () => {
    expect(pourcentage(0.453)).toBe("45,3 %");
    expect(nombre(0.601, 3)).toBe("0,601");
  });

  it("ne présente pas de niveaux quand l'ATR est indisponible", () => {
    expect(niveauxDisponibles({ indicateurs: { atr_14: null }, risque: { taille_position_recommandee: 0 } })).toBe(false);
    expect(niveauxDisponibles({ indicateurs: { atr_14: 61.6 }, risque: { taille_position_recommandee: 2 } })).toBe(true);
  });
});
