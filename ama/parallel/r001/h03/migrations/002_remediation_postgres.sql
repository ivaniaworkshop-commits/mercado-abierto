-- H03 R007 additive proposal; H00 owns admission/order. Isolated sandbox only.
BEGIN;
CREATE TABLE ama_h03_remediation (
    id VARCHAR(64) PRIMARY KEY NOT NULL,
    wish_id VARCHAR(80) NOT NULL,
    publication_ref VARCHAR(64) NOT NULL,
    reason VARCHAR(32) NOT NULL,
    state VARCHAR(24) NOT NULL,
    reviewed_revision INTEGER,
    corrected_revision INTEGER,
    resolved_revision INTEGER
);
COMMIT;
-- No destructive rollback on retained evidence. Disable endpoints before isolated teardown.
