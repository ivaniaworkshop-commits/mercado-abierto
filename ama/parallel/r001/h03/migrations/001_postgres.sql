-- H03 proposal only. H00 owns migration order. Run ONLY on isolated sandbox.
BEGIN;
CREATE TABLE ama_h03_lock (id INTEGER PRIMARY KEY);
INSERT INTO ama_h03_lock(id) VALUES (1);
CREATE TABLE ama_h03_wishes (id VARCHAR(80) PRIMARY KEY, cart_id VARCHAR(80) NOT NULL UNIQUE, owner_id VARCHAR(80) NOT NULL, revision INTEGER NOT NULL, state VARCHAR(24) NOT NULL, draft JSON NOT NULL, publication_id VARCHAR(80));
CREATE TABLE ama_h03_publications (id VARCHAR(80) PRIMARY KEY, wish_id VARCHAR(80) NOT NULL, snapshot JSON NOT NULL);
CREATE TABLE ama_h03_ledger (id VARCHAR(80) PRIMARY KEY, wish_id VARCHAR(80) NOT NULL, contribution_id VARCHAR(80) NOT NULL, actor_id VARCHAR(80) NOT NULL, offer_id VARCHAR(80) NOT NULL, kind VARCHAR(24) NOT NULL, amount_minor BIGINT NOT NULL, created_at VARCHAR(40) NOT NULL);
CREATE FUNCTION ama_h03_ledger_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'append_only'; END; $$;
CREATE TRIGGER ama_h03_ledger_immutable BEFORE UPDATE OR DELETE ON ama_h03_ledger FOR EACH ROW EXECUTE FUNCTION ama_h03_ledger_immutable();
CREATE TABLE ama_h03_contributions (id VARCHAR(80) PRIMARY KEY, wish_id VARCHAR(80) NOT NULL, actor_id VARCHAR(80) NOT NULL, publication_id VARCHAR(80) NOT NULL, amount_minor BIGINT NOT NULL, allocation JSON NOT NULL, state VARCHAR(24) NOT NULL, simulation_id VARCHAR(80));
CREATE TABLE ama_h03_cases (id VARCHAR(80) PRIMARY KEY, wish_id VARCHAR(80) NOT NULL, kind VARCHAR(24) NOT NULL, state VARCHAR(24) NOT NULL, detail JSON NOT NULL);
CREATE TABLE ama_h03_excess_movements (movement_id VARCHAR(80) PRIMARY KEY, wish_id VARCHAR(80) NOT NULL, source_contribution_id VARCHAR(80) NOT NULL, case_id VARCHAR(80) NOT NULL UNIQUE, amount_minor BIGINT NOT NULL);
CREATE TABLE ama_h03_idempotency (actor_id VARCHAR(80) NOT NULL, action VARCHAR(120) NOT NULL, key VARCHAR(100) NOT NULL, digest VARCHAR(64) NOT NULL, response JSON NOT NULL, PRIMARY KEY(actor_id,action,key));
COMMIT;
-- Rollback: only on disposable DB after evidence export, never destroy a retained ledger.
-- Disable the router first. Drop only ama_h03_* tables (reverse creation order);
-- drop ama_h03_ledger_immutable() after dropping its table. No legacy migration touched.
