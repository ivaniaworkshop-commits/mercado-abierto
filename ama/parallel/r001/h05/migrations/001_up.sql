-- Proposal for H00 migration ordering; PostgreSQL/SQLite compatible.
-- Only synthetic data in this round. No application migration chain edits.
CREATE TABLE ama_h05_address (
 id VARCHAR(32) NOT NULL PRIMARY KEY, owner_id VARCHAR(32) NOT NULL,
 label VARCHAR(80) NOT NULL, destination VARCHAR(120) NOT NULL, revision INTEGER NOT NULL
);
CREATE INDEX ix_ama_h05_address_owner_id ON ama_h05_address(owner_id);
CREATE TABLE ama_h05_ticket (
 id VARCHAR(32) NOT NULL PRIMARY KEY, owner_id VARCHAR(32) NOT NULL, category VARCHAR(30) NOT NULL,
 message TEXT NOT NULL, state VARCHAR(20) NOT NULL
);
CREATE INDEX ix_ama_h05_ticket_owner_id ON ama_h05_ticket(owner_id);
CREATE TABLE ama_h05_receipt (
 actor VARCHAR(32) NOT NULL, action VARCHAR(120) NOT NULL, key VARCHAR(128) NOT NULL,
 digest VARCHAR(64) NOT NULL, result TEXT NOT NULL, PRIMARY KEY(actor, action, key)
);
