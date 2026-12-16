-- H03: sandbox rollback only, after router disabled. Refuse to destroy retained queue evidence.
BEGIN;
LOCK TABLE ama_h03_remediation IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM ama_h03_remediation) THEN
        RAISE EXCEPTION 'remediation_evidence_retained';
    END IF;
END $$;
DROP TABLE ama_h03_remediation;
COMMIT;
