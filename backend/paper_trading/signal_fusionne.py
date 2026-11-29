"""Lecture du « Signal fusionné » de la Piste IA par D8, avec le mode dégradé convenu (D-048).

Contrat et règle : réponse de la Piste IA du 2026-10-27 (IA7, IA8, IA9, IA10).

- `GET {PISTE_IA_API_URL}/signaux/{id}` répond : le signal reçu est validé et utilisé tel quel ;
- réponse 404 : aucun signal, D8 « attend » ;
- service absent, injoignable ou réponse invalide : décision « technique seule », calculée ici avec les seules
  étapes 2 et 3 de la règle de fusion. Le sentiment n'y intervient jamais, et la Piste Quant ne décide rien
  d'autre que ce que le Signal quantitatif dit déjà.

D6 ne modifie jamais la taille ni les stops : D8 les calcule à l'exécution (D4).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

import httpx
from pydantic import ValidationError

from audit.logger import journaliser_decision
from contracts.schemas import (
    CopieSignalQuant,
    FacteurFusion,
    ParametresRegleFusion,
    SignalFusionne,
    SignalQuantitatif,
)

VARIABLE_ENV_PISTE_IA = "PISTE_IA_API_URL"
DELAI_APPEL_IA_SECONDES = 1.0  # le tableau de bord D7 doit répondre en moins de 3 s
# Valeurs proposées par la Piste IA (réponse du 2026-10-27, section 4), à valider par l'encadreur.
PARAMETRES_REGLE = ParametresRegleFusion(seuil_confiance=0.60, seuil_contraire=0.75, fraicheur_max_h=48)


def _copie_quant(signal: SignalQuantitatif) -> CopieSignalQuant:
    return CopieSignalQuant(
        version_contrat=signal.version_contrat,
        signal_entree=signal.signal_entree,
        taux_reussite_historique=signal.taux_reussite_historique,
        protocole_backtest=signal.protocole_backtest,
        date_calcul=signal.date_calcul_taux_reussite,
        niveau_risque=signal.niveau_risque.value if signal.niveau_risque is not None else None,
    )


def signal_technique_seule(signal: SignalQuantitatif, motif: str) -> SignalFusionne:
    """Décision sans sentiment (étapes 2 et 3 de la règle) ; `motif` dit pourquoi l'IA n'intervient pas."""
    entree = signal.signal_entree is True
    niveau = signal.niveau_risque.value if signal.niveau_risque is not None else "non disponible"
    if entree:
        explication = (
            f"Entrée proposée : croisement haussier, sentiment non disponible ({motif}), risque {niveau}."
        )
    elif signal.signal_entree is None:
        explication = f"Attente : signal d'entrée non calculable ({motif})."
    else:
        explication = f"Attente : pas de nouveau croisement haussier ({motif})."
    return SignalFusionne(
        signal_id=uuid5(NAMESPACE_URL, f"dinika:{signal.instrument_id}:{signal.timestamp.isoformat()}"),
        instrument_id=signal.instrument_id,
        horodatage=datetime.now(UTC),
        decision="entrer" if entree else "attendre",
        conviction="moderee" if entree else None,
        mode_fusion="technique_seule",
        explication=explication,
        facteurs=[
            FacteurFusion(
                source="quant",
                libelle="Croisement haussier clôture / SMA-20" if entree else "Aucun nouveau croisement",
                effet="confirme" if entree else "neutre",
            ),
            FacteurFusion(source="sentiment", libelle=motif, effet="non_disponible"),
            FacteurFusion(source="risque", libelle=f"Niveau de risque : {niveau}", effet="neutre"),
        ],
        quant=_copie_quant(signal),
        parametres_regle=PARAMETRES_REGLE,
    )


def lire_signal_fusionne(signal: SignalQuantitatif) -> SignalFusionne:
    """Signal fusionné courant d'un instrument ; ne lève jamais d'erreur si la Piste IA est absente (IA10)."""
    url = os.getenv(VARIABLE_ENV_PISTE_IA)
    if not url:
        return signal_technique_seule(signal, "Piste IA non connectée")
    try:
        adresse = f"{url.rstrip('/')}/signaux/{signal.instrument_id}"
        reponse = httpx.get(adresse, timeout=DELAI_APPEL_IA_SECONDES)
    except httpx.HTTPError as erreur:
        return _repli(signal, "Piste IA injoignable", type(erreur).__name__)
    if reponse.status_code == 404:
        repli = signal_technique_seule(signal, "aucun signal publié par la Piste IA")
        return repli.model_copy(update={"decision": "attendre", "conviction": None})
    if reponse.status_code != 200:
        return _repli(signal, "Piste IA indisponible", f"HTTP {reponse.status_code}")
    try:
        return SignalFusionne.model_validate(reponse.json())
    except (ValueError, ValidationError) as erreur:
        return _repli(signal, "réponse de la Piste IA invalide", type(erreur).__name__)


def _repli(signal: SignalQuantitatif, motif: str, type_erreur: str) -> SignalFusionne:
    journaliser_decision(
        "signal_fusionne_repli", signal.instrument_id, {"motif": motif, "type_erreur": type_erreur}
    )
    return signal_technique_seule(signal, motif)
