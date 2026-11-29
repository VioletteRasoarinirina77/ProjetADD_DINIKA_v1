-- Schéma PostgreSQL de la piste Quant (D-042), généré depuis stockage/schema.py (SQLAlchemy Core).
-- Le service le crée lui-même au démarrage (metadata.create_all) ; ce fichier sert à la documentation.

CREATE TABLE backtests (
	id_backtest VARCHAR(32) NOT NULL, 
	instrument_id VARCHAR(16) NOT NULL, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	taille_train INTEGER NOT NULL, 
	taille_test INTEGER NOT NULL, 
	nb_fenetres INTEGER, 
	debut_test TIMESTAMP WITH TIME ZONE, 
	fin_test TIMESTAMP WITH TIME ZONE, 
	nb_bougies INTEGER NOT NULL, 
	capital_virtuel FLOAT, 
	nb_trades INTEGER, 
	taux_reussite FLOAT, 
	sharpe FLOAT, 
	drawdown_max FLOAT, 
	dataset_version VARCHAR(16), 
	sha256 VARCHAR(64), 
	origine_donnees VARCHAR(32), 
	PRIMARY KEY (id_backtest)
);
CREATE INDEX ix_backtests_instrument_id ON backtests (instrument_id);

CREATE TABLE evaluations_ml (
	id SERIAL NOT NULL, 
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	instrument_id VARCHAR(16) NOT NULL, 
	modele VARCHAR(64) NOT NULL, 
	taille_train INTEGER NOT NULL, 
	taille_test INTEGER NOT NULL, 
	seuil FLOAT, 
	nb_signaux_test INTEGER, 
	auc FLOAT, 
	nb_trades INTEGER, 
	taux_reussite FLOAT, 
	sharpe FLOAT, 
	drawdown_max FLOAT, 
	dataset_version VARCHAR(16), 
	sha256 VARCHAR(64), 
	PRIMARY KEY (id)
);
CREATE INDEX ix_evaluations_ml_instrument_id ON evaluations_ml (instrument_id);

CREATE TABLE evenements_simulation (
	id SERIAL NOT NULL, 
	horodatage TIMESTAMP WITH TIME ZONE NOT NULL, 
	type VARCHAR(16) NOT NULL, 
	instrument_id VARCHAR(16) NOT NULL, 
	details JSON NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_evenements_simulation_instrument_id ON evenements_simulation (instrument_id);

CREATE TABLE signaux (
	id SERIAL NOT NULL, 
	instrument_id VARCHAR(16) NOT NULL, 
	horodatage_bougie TIMESTAMP WITH TIME ZONE NOT NULL, 
	publie_le TIMESTAMP WITH TIME ZONE NOT NULL, 
	version_contrat VARCHAR(16) NOT NULL, 
	signal_entree BOOLEAN, 
	taux_reussite_historique FLOAT, 
	niveau_risque VARCHAR(16), 
	taille_position INTEGER NOT NULL, 
	stop_loss FLOAT NOT NULL, 
	take_profit FLOAT NOT NULL, 
	rsi_14 FLOAT, 
	atr_14 FLOAT, 
	id_execution VARCHAR(64), 
	PRIMARY KEY (id)
);
CREATE INDEX ix_signaux_instrument_id ON signaux (instrument_id);

CREATE TABLE trades (
	id SERIAL NOT NULL, 
	id_backtest VARCHAR(32) NOT NULL, 
	numero INTEGER NOT NULL, 
	entree_ts TIMESTAMP WITH TIME ZONE NOT NULL, 
	sortie_ts TIMESTAMP WITH TIME ZONE NOT NULL, 
	prix_entree FLOAT NOT NULL, 
	prix_sortie FLOAT NOT NULL, 
	taille INTEGER NOT NULL, 
	pnl_points FLOAT NOT NULL, 
	pnl_dollars FLOAT NOT NULL, 
	motif_sortie VARCHAR(16) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(id_backtest) REFERENCES backtests (id_backtest) ON DELETE CASCADE
);
CREATE INDEX ix_trades_id_backtest ON trades (id_backtest);

CREATE TABLE campagnes_simulation (
	id SERIAL NOT NULL,
	cree_le TIMESTAMP WITH TIME ZONE NOT NULL,
	instrument_id VARCHAR(16) NOT NULL,
	taille_hors_echantillon INTEGER NOT NULL,
	debut_zone TIMESTAMP WITH TIME ZONE,
	capital_initial FLOAT NOT NULL,
	capital_final FLOAT NOT NULL,
	nb_trades INTEGER NOT NULL,
	multiplicateur_atr FLOAT,
	journal JSON NOT NULL,
	dataset_version VARCHAR(16),
	sha256 VARCHAR(64),
	PRIMARY KEY (id)
);
CREATE INDEX ix_campagnes_simulation_instrument_id ON campagnes_simulation (instrument_id);
