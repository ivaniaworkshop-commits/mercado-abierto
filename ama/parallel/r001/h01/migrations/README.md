# Migration proposal
Use rio_pey_codi.ama_h01.metadata.create_all(bind) and insert gate row id=1,n=0 inside migration transaction; integrate as H00-owned Alembic revision. Six namespaced tables (gate, store, offer, reservation, op, history). No cross-module FK; rollback in isolated test only via metadata.drop_all(bind), destructive to H01 data, never apply to live data. PostgreSQL uses transactional write gate row; SQLite limited fallback.

## Additive v2
Seventh table ama_h01_reversal: composite PK (order_id,group_id), reservation_id FK within H01 and index, actor and canonical lines text. Create via metadata or H00 Alembic in same migration transaction; no backfill of nonexistent historical reversal receipts. V1 six tables unchanged. Downgrade only disposable sandbox or after verifying zero reversal rows; dropping credited provenance with retained inventory is unsafe. H00 owns integration.
