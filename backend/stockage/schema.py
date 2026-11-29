"""Schéma relationnel de la piste Quant (D-042), écrit avec SQLAlchemy Core.

Le même schéma sert PostgreSQL en exploitation (`postgresql+psycopg://...`) et SQLite en mémoire dans les
tests : aucune requête propre à un moteur. Les données de marché (bougies) n'y figurent PAS : elles relèvent
de la piste Data (offre technique §2.6) et du pack gelé. Seuls les RÉSULTATS du moteur sont stockés.

Tables :
- `backtests` : un walk-forward lancé par `POST /backtest`, avec son protocole, ses métriques et la provenance
  des données (version, empreinte SHA-256) ;
- `trades` : les trades de la zone TEST d'un backtest (clé étrangère vers `backtests`) ;
- `signaux` : chaque Signal quantitatif publié (chauffe ou nouvelle bougie) et son identifiant d'exécution ;
- `evenements_simulation` : copie interrogeable du journal D8 (le fichier reste la référence, D-037) ;
- `evaluations_ml` : résultats d'évaluation walk-forward du filtre d'apprentissage automatique (D-043) ;
- `campagnes_simulation` : campagnes D8 sur la zone hors-échantillon, avec leur journal de trades (D-047).
"""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
)

metadata = MetaData()

backtests = Table(
    "backtests",
    metadata,
    Column("id_backtest", String(32), primary_key=True),
    Column("instrument_id", String(16), nullable=False, index=True),
    Column("cree_le", DateTime(timezone=True), nullable=False),
    Column("taille_train", Integer, nullable=False),
    Column("taille_test", Integer, nullable=False),
    Column("nb_fenetres", Integer),
    Column("debut_test", DateTime(timezone=True)),
    Column("fin_test", DateTime(timezone=True)),
    Column("nb_bougies", Integer, nullable=False),
    Column("capital_virtuel", Float),
    Column("nb_trades", Integer),
    Column("taux_reussite", Float),
    Column("sharpe", Float),
    Column("drawdown_max", Float),
    Column("dataset_version", String(16)),
    Column("sha256", String(64)),
    Column("origine_donnees", String(32)),
)

trades = Table(
    "trades",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("id_backtest", String(32), ForeignKey("backtests.id_backtest", ondelete="CASCADE"), nullable=False,
           index=True),
    Column("numero", Integer, nullable=False),
    Column("entree_ts", DateTime(timezone=True), nullable=False),
    Column("sortie_ts", DateTime(timezone=True), nullable=False),
    Column("prix_entree", Float, nullable=False),
    Column("prix_sortie", Float, nullable=False),
    Column("taille", Integer, nullable=False),
    Column("pnl_points", Float, nullable=False),
    Column("pnl_dollars", Float, nullable=False),
    Column("motif_sortie", String(16), nullable=False),
)

signaux = Table(
    "signaux",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("instrument_id", String(16), nullable=False, index=True),
    Column("horodatage_bougie", DateTime(timezone=True), nullable=False),
    Column("publie_le", DateTime(timezone=True), nullable=False),
    Column("version_contrat", String(16), nullable=False),
    Column("signal_entree", Boolean),
    Column("taux_reussite_historique", Float),
    Column("niveau_risque", String(16)),
    Column("taille_position", Integer, nullable=False),
    Column("stop_loss", Float, nullable=False),
    Column("take_profit", Float, nullable=False),
    Column("rsi_14", Float),
    Column("atr_14", Float),
    Column("id_execution", String(64)),
)

evenements_simulation = Table(
    "evenements_simulation",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("horodatage", DateTime(timezone=True), nullable=False),
    Column("type", String(16), nullable=False),
    Column("instrument_id", String(16), nullable=False, index=True),
    Column("details", JSON, nullable=False),
)

evaluations_ml = Table(
    "evaluations_ml",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cree_le", DateTime(timezone=True), nullable=False),
    Column("instrument_id", String(16), nullable=False, index=True),
    Column("modele", String(64), nullable=False),
    Column("taille_train", Integer, nullable=False),
    Column("taille_test", Integer, nullable=False),
    Column("seuil", Float),
    Column("nb_signaux_test", Integer),
    Column("auc", Float),
    Column("nb_trades", Integer),
    Column("taux_reussite", Float),
    Column("sharpe", Float),
    Column("drawdown_max", Float),
    Column("dataset_version", String(16)),
    Column("sha256", String(64)),
)

campagnes_simulation = Table(
    "campagnes_simulation",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cree_le", DateTime(timezone=True), nullable=False),
    Column("instrument_id", String(16), nullable=False, index=True),
    Column("taille_hors_echantillon", Integer, nullable=False),
    Column("debut_zone", DateTime(timezone=True)),
    Column("capital_initial", Float, nullable=False),
    Column("capital_final", Float, nullable=False),
    Column("nb_trades", Integer, nullable=False),
    Column("multiplicateur_atr", Float),
    Column("journal", JSON, nullable=False),
    Column("dataset_version", String(16)),
    Column("sha256", String(64)),
)
