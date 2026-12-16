-- H04 isolated proposal; H00 controls migration order.
CREATE TABLE ama_h04_rfq (id VARCHAR(64) PRIMARY KEY, revision INTEGER NOT NULL, body JSON NOT NULL);
CREATE TABLE ama_h04_receipt (key VARCHAR(64) PRIMARY KEY, digest VARCHAR(64) NOT NULL, body JSON NOT NULL);
-- Rollback only after explicit H00 approval and backup; destructive:
-- DROP TABLE ama_h04_receipt;
-- DROP TABLE ama_h04_rfq;
