import { useEffect, useState } from "react";
import { api } from "./api";
import { Chargement, Erreur, Pastille } from "./composants/Etat";
import { useDonnees } from "./useDonnees";
import { aidePage, BANDEAU, libellePage, rubriqueDe, TOUTES_LES_PAGES } from "./navigation";
import { usePreferences, useThemeEffectif } from "./preferences";
import BarreLaterale from "./composants/BarreLaterale";
import FluxTempsReel from "./composants/FluxTempsReel";
import Graphiques from "./composants/Graphiques";
import Historique from "./composants/Historique";
import PanneauRisque from "./composants/PanneauRisque";
import PaperTrading from "./composants/PaperTrading";
import PisteQuant from "./composants/PisteQuant";
import Profil from "./composants/Profil";
import TableauDeBord from "./composants/TableauDeBord";
import ValidationD3 from "./composants/ValidationD3";

export { BANDEAU }; // rappel permanent D7, affiché discrètement en bas de la barre latérale

// Page -> écran. Les écrans existants ne changent pas : seule la navigation autour d'eux est nouvelle.
const ECRANS = {
  tableau: TableauDeBord,
  simulation: PaperTrading,
  flux: FluxTempsReel,
  indicateurs: Graphiques,
  backtest: ValidationD3,
  ml: (props) => <ValidationD3 {...props} filtreOuvert />, // ancienne adresse #ml : D3, filtre ouvert
  risque: PanneauRisque,
  historique: Historique,
};

const INTERVALLE_SANTE_MS = 15000;
// Les services ne s'affichent que s'ils posent problème (l'état complet est dans Profil).
function AlerteServices() {
  const sante = useDonnees(() => api.sante(), [], INTERVALLE_SANTE_MS);
  if (sante.chargement) return null;
  if (sante.erreur) return <Pastille ton="attention">Service quantitatif injoignable</Pastille>;
  if (sante.donnees.stockage === "injoignable") return <Pastille ton="attention">Historique PostgreSQL injoignable</Pastille>;
  return null;
}

// Bascule du thème, en haut à droite. Elle enregistre le même réglage que le choix « Thème » du profil
// (qui garde en plus l'option « Automatique »). Le mode actif est annoncé par aria-pressed, pas par la couleur seule.
const ICONES_THEME = {
  light: "M12 4V2m0 20v-2m8-8h2M2 12h2m13.66-5.66 1.41-1.41M4.93 19.07l1.41-1.41m0-11.32L4.93 4.93m14.14 14.14-1.41-1.41M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z",
  dark: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z",
};

function BasculeTheme({ theme, surChoix }) {
  const effectif = useThemeEffectif(theme);
  return (
    <div className="bascule-theme" role="group" aria-label="Thème d'affichage">
      {[
        ["light", "Clair"],
        ["dark", "Sombre"],
      ].map(([valeur, libelle]) => (
        <button
          key={valeur}
          type="button"
          aria-pressed={effectif === valeur}
          aria-label={libelle}
          title={`Mode ${libelle.toLowerCase()}`}
          onClick={() => surChoix(valeur)}
        >
          <svg className="icone" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d={ICONES_THEME[valeur]} />
          </svg>
          <span>{libelle}</span>
        </button>
      ))}
    </div>
  );
}

function pageDeLAdresse(accueil) {
  const id = window.location.hash.slice(1);
  if (TOUTES_LES_PAGES.includes(id)) return id;
  return TOUTES_LES_PAGES.includes(accueil) ? accueil : "tableau";
}

export default function App() {
  const { preferences, modifier, reinitialiser } = usePreferences();
  // L'adresse garde la page ouverte (#simulation) : un rechargement ou un lien revient au même écran.
  const [page, setPageCourante] = useState(() => pageDeLAdresse(preferences.accueil));
  const [menuOuvert, setMenuOuvert] = useState(false);
  const setPage = (id) => {
    setPageCourante(id);
    window.location.hash = id;
    document.documentElement.scrollTop = 0; // nouvelle page : on repart du haut
  };
  useEffect(() => {
    const surAdresse = () => setPageCourante(pageDeLAdresse(preferences.accueil));
    window.addEventListener("hashchange", surAdresse);
    return () => window.removeEventListener("hashchange", surAdresse);
  }, [preferences.accueil]);

  // Instruments et paramètres lus dans la configuration du moteur (GET /instruments), jamais recopiés ici.
  const instruments = useDonnees(() => api.instruments(), []);
  const [choix, setChoix] = useState(null);
  const liste = instruments.donnees ?? [];
  const prefere = liste.find((i) => i.instrument_id === preferences.instrument && i.disponible)?.instrument_id;
  const instrument = choix ?? prefere ?? liste.find((i) => i.disponible)?.instrument_id;
  const config = liste.find((i) => i.instrument_id === instrument);

  let contenu;
  if (instruments.chargement) contenu = <Chargement texte="Chargement de la configuration…" />;
  else if (instruments.erreur) contenu = <Erreur erreur={instruments.erreur} />;
  else if (page === "profil")
    contenu = <Profil instruments={liste} preferences={preferences} modifier={modifier} reinitialiser={reinitialiser} />;
  else if (!config) contenu = <p>Aucun instrument disponible : aucun pack de données réelles n'est configuré.</p>;
  else {
    const Ecran = ECRANS[page];
    const ecran = <Ecran key={instrument} instrument={instrument} config={config} surOnglet={setPage} />;
    contenu =
      rubriqueDe(page).id === "quant" ? (
        <PisteQuant page={page} surPage={setPage} config={config}>
          {ecran}
        </PisteQuant>
      ) : (
        ecran
      );
  }

  return (
    <div className="application">
      <BarreLaterale
        page={page}
        surPage={setPage}
        ouverte={menuOuvert}
        surFermer={() => setMenuOuvert(false)}
        nom={preferences.nom}
      />
      {menuOuvert && <div className="voile" aria-hidden="true" onClick={() => setMenuOuvert(false)} />}
      <div className="zone-principale">
        <header className="barre-haut">
          <button
            className="bouton-menu"
            aria-label="Menu"
            aria-expanded={menuOuvert}
            aria-controls="barre-laterale"
            onClick={() => setMenuOuvert((o) => !o)}
          >
            <span aria-hidden="true">☰</span>
          </button>
          <div className="titre-page">
            <h1>{libellePage(page)}</h1>
            <p className="sous-titre">{aidePage(page)}</p>
          </div>
          <div className="entete-droite">
            <div className="pastilles">
              <AlerteServices />
            </div>
            <label className="choix-instrument">
              Instrument
              <select value={instrument ?? ""} onChange={(e) => setChoix(e.target.value)} disabled={!liste.length}>
                {liste.map((i) => (
                  <option key={i.instrument_id} value={i.instrument_id} disabled={!i.disponible}>
                    {i.instrument_id} — {i.libelle ?? i.instrument_id}
                    {i.disponible ? "" : " — non autorisé"}
                  </option>
                ))}
              </select>
            </label>
            <BasculeTheme theme={preferences.theme} surChoix={(t) => modifier("theme", t)} />
          </div>
        </header>
        <main>{contenu}</main>
      </div>
    </div>
  );
}
