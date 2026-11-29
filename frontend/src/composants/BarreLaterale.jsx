// Barre latérale de l'espace Trader : six rubriques. Sous « Piste QUANTITATIF », le texte « D2, D3, D4 » : le code
// de la dimension ouverte dans le contenu est écrit en doré (synchronisé avec le sélecteur du contenu).
// Sur téléphone, elle devient un tiroir ouvert par le bouton « Menu » de la barre du haut.
import { BANDEAU, PAGES_QUANT, pageQuantAffichee, RUBRIQUES, rubriqueDe } from "../navigation";
import { initiales } from "../preferences";

const TRACES = {
  tableau: "M4 13h6V4H4v9Zm0 7h6v-5H4v5Zm10 0h6v-9h-6v9Zm0-16v5h6V4h-6Z",
  simulation: "M4 18l5-6 4 3 7-9M4 20h16",
  flux: "M3 12h4l2-6 4 12 2-6h6",
  quant: "M5 19V9m5 10V5m5 14v-7m5 7V8",
  historique: "M12 7v5l3 2M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4",
  profil: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8a7 7 0 0 1 14 0",
};

export function Icone({ nom }) {
  return (
    <svg className="icone" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={TRACES[nom]} />
    </svg>
  );
}

export default function BarreLaterale({ page, surPage, ouverte, surFermer, nom }) {
  const active = rubriqueDe(page).id;
  // Dimension ouverte dans la piste quantitative (D2, D3 ou D4), lue sur la même page que le contenu.
  const codeQuant = PAGES_QUANT.find((p) => p.id === pageQuantAffichee(page))?.code;
  const lien = (id, contenu, classe = "") => (
    <a
      href={`#${id}`}
      className={classe}
      aria-current={page === id ? "page" : undefined}
      onClick={(e) => {
        e.preventDefault();
        surPage(id);
        surFermer();
      }}
    >
      {contenu}
    </a>
  );

  return (
    <aside className={`barre-laterale${ouverte ? " ouverte" : ""}`} id="barre-laterale">
      <div className="marque">
        <span className="logo" aria-hidden="true">
          D
        </span>
        <span>
          <strong>DINIKA</strong>
          <small>Espace Trader</small>
        </span>
      </div>
      <nav aria-label="Espace Trader">
        <ul>
          {RUBRIQUES.map((r) => (
            <li key={r.id} className={active === r.id ? "rubrique-active" : ""}>
              {lien(
                r.pages[0],
                <>
                  <Icone nom={r.icone} />
                  <span className="lien-texte">
                    {r.libelle}
                    {r.id === "quant" ? (
                      <small>
                        {PAGES_QUANT.map((p, i) => (
                          <span key={p.id}>
                            {i > 0 && ", "}
                            {/* Seul le code de la dimension ouverte change : sa couleur, en doré. */}
                            <span className={active === "quant" && p.code === codeQuant ? "code-dore" : undefined}>{p.code}</span>
                          </span>
                        ))}
                      </small>
                    ) : (
                      r.code && <small>{r.code}</small>
                    )}
                  </span>
                </>,
                `lien-rubrique${active === r.id ? " actif" : ""}`,
              )}
            </li>
          ))}
        </ul>
      </nav>
      <div className="pied-barre">
        <div className="identite">
          <span className="avatar" aria-hidden="true">
            {initiales(nom)}
          </span>
          <strong>{nom?.trim() || "Trader"}</strong>
        </div>
        <p className="mention-simulation" role="note">
          {BANDEAU}
        </p>
      </div>
    </aside>
  );
}
