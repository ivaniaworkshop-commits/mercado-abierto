# AMA H02 — isolated buyer / checkout

Status: **PASS_CI_ISOLATED_F2E_WITH_EXPLICIT_RESIDUES**. Not production readiness. See HANDOFF.json for receipts and limits.

## Start isolated UI (from this branch checkout)

```bash
cd source/app
python -m pip install -e '.[test]'
AMA_H02_FIXTURE=1 AMA_H02_DB=sqlite:///./h02-isolated-demo.db PYTHONPATH=tests/ama_h02 python -m uvicorn harness:standalone --factory --host 127.0.0.1 --port 8762
```

Open http://127.0.0.1:8762/ . Only synthetic data. Search, add as guest, login test-buyer-a, choose PICKUP, quote, accept, confirm, simulate payment, reload and list orders. Use a separate browser context for buyer B. Do not expose the fixture harness beyond localhost.

## Test

```bash
cd source/app
python -m pip install -e '.[test]' playwright
python -m playwright install chromium
AMA_H02_BROWSER=1 python -m pytest -q -ra tests/ama_h02
```

Without the disposable PostgreSQL service and AMA_H02_PG, the PostgreSQL-only test is explicitly skipped. CI uses an isolated PostgreSQL 16 service and no real infrastructure. See workflow for its exact isolated service configuration. Final CI run 49694224603, job 153075305520, 11 passed / 0 failed / 0 skipped; artifact 16952567416.

## Integration

H00 only: mount router and static UI; pass method-aware principal dependency, caller-owned SQLAlchemy uow via h02.uow, fixture-gated adapters, and explicit sandbox/simulation gates. Do not enable test auth in production. Export Buyer(ports).order_ports() to the shared port registry. Apply SQL proposal only through H00 migration ordering; no legacy tables changed. No live payment/fulfillment or production promotion.

## Decisions / limits

H02 makes one transaction for reserve+consume+order and does not create long-lived holds; fixture release/expiry tested. Public-cart publication is not implemented here; selection is session-local and guest state memory-only. RFQ authorization must be injected; only draft cancellation supported before stock consumption. Per-node acceptance remains open. See HANDOFF for full risk and CI genealogy.
