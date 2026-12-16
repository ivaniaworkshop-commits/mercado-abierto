# H03 sandbox · wishes / contributions
Authority: a94779d8820ab8a8e8741e0ea96b7d50ac17f51a; frozen functional baseline f81eded0059a3170922c12fbaebcd980c5a2e02c.
No main, production, external provider, real payment, identity or data. H00 owns integration.
 
Run from repository root:
```sh
python -m pip install -e 'source/app[test]' playwright
python -m playwright install chromium
PYTHONPATH=source/app:source/app/tests python -m pytest -q source/app/tests/ama_h03
H03_TEST_MODE=1 H03_TEST_DATABASE_URL=sqlite:////tmp/ama-h03-disposable.db PYTHONPATH=source/app:source/app/tests python source/app/tests/ama_h03/harness.py
```
Open http://127.0.0.1:8073/h03/; only synthetic actors and texts. Owner: consent, save draft, preview, confirm. Separate context: test-buyer-b, search, detail, reserve amount in cents, confirm and receipt. Reload and search again. Owner list → withdraw; operator cases → moderation. API includes excess observation and payer review; no live financial event or reassignment.
 
Integration: build_router(*,ports,principal_dependency), prefix /api/ama/v1/wish. Required added wiring h03.mode=TEST_ONLY, h03.session_factory, h03.cart_snapshot (validated read of owner cart/lines/revision); frozen catalog.get_offer, payment.simulate, orders.get ports. H00 must supply server-derived principal and CSRF; harness headers are never real auth. build_read_ports exposes wishes.obligations and wishes.list using caller-owned session. PostgreSQL migration proposal 001_postgres.sql; harness uses SQLAlchemy metadata. Global H03 lock serializes all writes (correctness first, not scale). SQLite uses BEGIN IMMEDIATE; PostgreSQL lock row. 
   
Limits: preview token binds exact content/revision but deterministic, not a signed human consent; classifier is pattern detection, not guaranteed absence of PII; fixtures only. Excess reassignment and return remain HOLD (no provider or contractual authorization in frozen fixture); distinct synthetic movement and explicit payer review are persisted without claiming settlement. No automated release/expiry of pending reservations; funded withdrawal opens case and retains obligations. The UI includes excess review and operator reconciliation controls; these P1 controls require a separate browser F2E beyond the original P0 vertical. No production readiness.
