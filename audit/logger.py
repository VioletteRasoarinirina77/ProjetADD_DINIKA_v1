"""Journal d'audit structuré (comble le CDC §5.2, non fonctionnel global : "journal d'audit").

Objectif : garder une trace horodatée, structurée (JSON) et exploitable
de chaque requête traitée par le service (main.py) et de la DÉCISION
renvoyée (le signal, ou le résultat de backtest lui-même) — pas seulement
"une requête est arrivée", mais "voici précisément ce qui a été répondu".

Pourquoi c'est important ici précisément : le principe directeur du projet
est "aide à la décision, jamais un décideur". Un journal d'audit est ce qui
permet de PROUVER après coup quel signal a été donné, quand, et sur quelle
base — plutôt que de devoir faire confiance sur parole. C'est aussi la
même logique que le "journal horodaté" déjà exigé pour D8 (paper-trading),
étendue ici à TOUT le service, pas seulement aux trades simulés.

Format : JSON Lines (1 objet JSON par ligne) dans logs/audit.jsonl — facile
à parser, agréger, ou charger dans un outil de supervision plus tard, sans
jamais changer le format existant (on ajoute des lignes, on n'en modifie
jamais).

Identifiant de corrélation (point d'audit A9, CLAUDE.md §5) : chaque ligne porte
`id_execution`. Toutes les lignes d'une même exécution (une requête HTTP, ou un
bloc `with execution():`) partagent le même identifiant ; hors de tout bloc, c'est
l'identifiant du processus. On retrouve ainsi tous les événements d'un calcul.
"""

import json
import logging
import re
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

DOSSIER_LOGS = Path(__file__).parent.parent / "logs"
DOSSIER_LOGS.mkdir(exist_ok=True)
FICHIER_AUDIT = DOSSIER_LOGS / "audit.jsonl"

# Un identifiant reçu de l'extérieur n'est repris que s'il est court et sans caractère spécial
# (pas d'injection de texte arbitraire dans le journal).
FORMAT_ID_EXECUTION = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ID_PROCESSUS = uuid.uuid4().hex[:16]
_id_execution: ContextVar[str | None] = ContextVar("id_execution", default=None)


def nouvel_id_execution() -> str:
    """Identifiant aléatoire d'une exécution (16 caractères hexadécimaux)."""
    return uuid.uuid4().hex[:16]


def id_execution_valide(valeur: str | None) -> bool:
    """Vrai si `valeur` peut servir d'identifiant d'exécution (voir FORMAT_ID_EXECUTION)."""
    return valeur is not None and FORMAT_ID_EXECUTION.fullmatch(valeur) is not None


def id_execution_courant() -> str:
    """Identifiant de l'exécution en cours, ou celui du processus hors de tout bloc `execution()`."""
    return _id_execution.get() or ID_PROCESSUS


@contextmanager
def execution(id_execution: str | None = None) -> Iterator[str]:
    """Toutes les lignes journalisées dans ce bloc portent le même `id_execution`.

    `id_execution` invalide ou absent : un nouvel identifiant est tiré.
    """
    valeur = id_execution if id_execution_valide(id_execution) else nouvel_id_execution()
    jeton = _id_execution.set(valeur)
    try:
        yield valeur
    finally:
        _id_execution.reset(jeton)


class FormateurJSON(logging.Formatter):
    """Convertit chaque enregistrement en une ligne JSON structurée, plutôt.

    qu'un message texte libre — un vrai journal d'audit doit être exploitable
    par un programme (recherche, agrégation), pas seulement lisible par un humain.
    """

    def format(self, enregistrement: logging.LogRecord) -> str:
        """Sérialise l'enregistrement de log en une ligne JSON (voir FormateurJSON)."""
        objet = {
            "timestamp": datetime.now(UTC).isoformat(),
            "niveau": enregistrement.levelname,
            "evenement": enregistrement.getMessage(),
            "id_execution": id_execution_courant(),
        }
        objet.update(getattr(enregistrement, "champs_supplementaires", {}))
        return json.dumps(objet, ensure_ascii=False, default=str)


def _construire_logger() -> logging.Logger:
    logger = logging.getLogger("dinika.audit")
    logger.setLevel(logging.INFO)
    if logger.handlers:  # évite les handlers en double si le module est importé plusieurs fois
        return logger

    gestionnaire_fichier = logging.FileHandler(FICHIER_AUDIT, encoding="utf-8")
    gestionnaire_fichier.setFormatter(FormateurJSON())
    logger.addHandler(gestionnaire_fichier)

    gestionnaire_console = logging.StreamHandler(sys.stdout)
    gestionnaire_console.setFormatter(FormateurJSON())
    logger.addHandler(gestionnaire_console)

    logger.propagate = False  # évite les doublons via le logger racine
    return logger


logger_audit = _construire_logger()


def journaliser_requete(
    methode: str, chemin: str, statut_code: int, duree_ms: float, type_erreur: str | None = None
) -> None:
    """Trace HTTP générique — une ligne par requête reçue par le service.

    `type_erreur` : nom de la classe d'une exception interne (ex. « RuntimeError »), écrit seulement pour une
    requête qui a échoué. Jamais le message ni la trace : ils peuvent contenir des données de la requête.
    """
    champs = {
        "type": "requete_http",
        "methode": methode,
        "chemin": chemin,
        "statut_code": statut_code,
        "duree_ms": round(duree_ms, 2),
    }
    if type_erreur is not None:
        champs["type_erreur"] = type_erreur
    logger_audit.info("requete_http", extra={"champs_supplementaires": champs})


def journaliser_decision(type_decision: str, instrument_id: str, details: dict) -> None:
    """Trace la DÉCISION renvoyée par le système — pas seulement que la requête.

    a eu lieu, mais CE QUI a été répondu, pour l'explicabilité exigée par le CDC.
    """
    logger_audit.info(
        type_decision,
        extra={
            "champs_supplementaires": {
                "type": type_decision,
                "instrument_id": instrument_id,
                **details,
            }
        },
    )
