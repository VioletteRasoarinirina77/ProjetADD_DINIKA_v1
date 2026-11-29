// Préférences du trader, gardées dans CE navigateur uniquement (aucun compte, aucune donnée envoyée au serveur).
// Le stockage local peut être indisponible (navigation privée, blocage) : on retombe alors sur les valeurs par défaut.
import { useEffect, useState } from "react";

const CLE = "dinika.preferences.v1";

export const PREFERENCES_DEFAUT = {
  nom: "",
  instrument: "",
  accueil: "tableau",
  theme: "auto",
};

export function lirePreferences() {
  try {
    const brut = window.localStorage.getItem(CLE);
    return brut ? { ...PREFERENCES_DEFAUT, ...JSON.parse(brut) } : { ...PREFERENCES_DEFAUT };
  } catch {
    return { ...PREFERENCES_DEFAUT };
  }
}

function ecrire(preferences) {
  try {
    window.localStorage.setItem(CLE, JSON.stringify(preferences));
  } catch {
    // stockage indisponible : les préférences valent pour la session en cours seulement
  }
}

export function usePreferences() {
  const [preferences, setPreferences] = useState(lirePreferences);
  useEffect(() => {
    ecrire(preferences);
    const racine = document.documentElement;
    if (preferences.theme === "auto") delete racine.dataset.theme;
    else racine.dataset.theme = preferences.theme;
  }, [preferences]);
  const modifier = (champ, valeur) => setPreferences((p) => ({ ...p, [champ]: valeur }));
  const reinitialiser = () => setPreferences({ ...PREFERENCES_DEFAUT });
  return { preferences, modifier, reinitialiser };
}

// Thème réellement affiché : « auto » suit le réglage de l'appareil (et le suit s'il change pendant la session).
const REQUETE_SOMBRE = "(prefers-color-scheme: dark)";
function systemeSombre() {
  try {
    return window.matchMedia?.(REQUETE_SOMBRE).matches ?? false;
  } catch {
    return false;
  }
}

export function useThemeEffectif(theme) {
  const [sombre, setSombre] = useState(systemeSombre);
  useEffect(() => {
    const requete = window.matchMedia?.(REQUETE_SOMBRE);
    if (!requete?.addEventListener) return undefined;
    const surChangement = (e) => setSombre(e.matches);
    requete.addEventListener("change", surChangement);
    return () => requete.removeEventListener("change", surChangement);
  }, []);
  if (theme === "light" || theme === "dark") return theme;
  return sombre ? "dark" : "light";
}

export function initiales(nom) {
  const mots = (nom ?? "").trim().split(/\s+/).filter(Boolean);
  if (!mots.length) return "T";
  return mots
    .slice(0, 2)
    .map((m) => m[0].toUpperCase())
    .join("");
}
