// Rubrique « Piste quantitative » : sous-onglets D2, D3, D4, ce que fait la dimension ouverte, puis sa page détaillée.
import { PAGES_QUANT, pageQuantAffichee } from "../navigation";

export default function PisteQuant({ page, surPage, config, children }) {
  const courante = PAGES_QUANT.find((p) => p.id === pageQuantAffichee(page)) ?? PAGES_QUANT[0];
  return (
    <div className="piste-quant">
      <div className="sous-onglets" role="tablist" aria-label="Dimensions de la piste quantitative">
        {PAGES_QUANT.map((p) => (
          <button
            key={p.id}
            role="tab"
            aria-selected={p.id === courante.id}
            className={p.id === courante.id ? "actif" : ""}
            onClick={() => surPage(p.id)}
          >
            <span className="code">{p.code}</span> {p.libelle}
          </button>
        ))}
      </div>
      <section className="presentation-dimension" aria-label={`Ce que fait ${courante.code} : ${courante.libelle}`}>
        <span className="badge-dimension">{courante.code}</span>
        <ul className="fonctions">
          {courante.fonctions(config).map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      </section>
      <div role="tabpanel">{children}</div>
    </div>
  );
}
