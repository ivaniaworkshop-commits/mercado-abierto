# H05 — standalone isolated sandbox
Existing /v1/auth routes use AccountService with mandatory email verification (Mailer memory in tests only). No replacement authentication, no browser-supplied principal. Signup creates the existing service's merchant record; BUYER is default, not SELLER. Seller requires an explicit server grant intersected with owner/admin membership; operator is a separate server-side grant, not inherited. H00 owns real grant policy and wiring.

Run from repository root:
```sh
cd source/app
python -m pip install -e '.[test]' playwright
python -m playwright install chromium
python -m pytest -q tests/ama_h05 --junitxml=h05-junit.xml
```
Manual sandbox: from source/app, run `PYTHONPATH=tests/ama_h05 python -c 'import tempfile,pathlib,uvicorn; from harness import make_app; app,*_=make_app(pathlib.Path(tempfile.mkdtemp())/"sandbox.sqlite"); uvicorn.run(app,host="127.0.0.1",port=8765)'`. Open http://127.0.0.1:8765/ama/h05/. The outbox is intentionally NOT exposed over HTTP: automated browser tests read it in-process. For manual signup verification use an in-process test driver, not a debug endpoint. Enter only synthetic test input.
Click path: register → verify from in-process mail → profile → private address → order, cart, wishes, RFQ → support → logout. Return target is a symbolic allowlist; H00 maps it to the shared shell, never auto-executes.

Integration: mount existing identity router once; inject `ports["account.service"]` and `make_principal_dependency(accounts, grants=trusted_server_callback)` with `AccountService(cookie_secure=True)` into `build_router`. Mount static directory at /ama/h05; H00 updates package-data and shared navigation. Apply proposed SQL via coordinated migrations, do not use create_all in production. Existing auth endpoints retain existing rate limiting, token rotation, session controls and mail policies.

Ports: identity.principal via make_principal_dependency; orders.list/get, wishes.list, rfq.list per frozen contract. CONTRACT v2 admits carts.list as a required own-only read port; absence or malformed projection returns 503. Fixture aliases live only in tests; production grants, provider email, integrated ports, consent/retention/deletion policy and production security review are not certified. No actual accounts, real data, secret access, external payment, deployment or main.

## Contract v2 (H00 d7494df971da9eb5e26632020b34d9dc8785531f)
- H05 accepts the existing secure AccountService by default, rejecting insecure configuration at principal factory/router construction. Explicit `allow_insecure_loopback_test=True` is only for isolated HTTP tests; both request hostname and client peer must be loopback. H00 must construct the shared AccountService with `cookie_secure=True` outside that test harness and enforce private/error no-store at application middleware. This gate does not change the shared auth router or prove TLS deployment.
- Each H05 read endpoint opens its own non-null caller-owned SQLAlchemy session; adapters must use it without commit/network/fallback sessions. H05 closes the read session after materialized DTO return. H00 must ensure trusted adapters and same database; no direct access to other module tables from H05.
- GET /carts accepts cursor and limit (1–100, default 50). H05 requests scope=own and projects exactly cart_id,name,state,revision,line_count,updated_at; unexpected extra fields discarded, missing/invalid shape 503, no fallback. H02 owns actual ownership and cursor semantics. WIRE ratification (H00 ccb2a00f867842dcf8bd7019b4e8b4a17c77fe37): updated_at must be RFC3339 UTC (uppercase T, Z or +00:00) or null for unknown legacy timestamps; preserve exactly, reject integers, invalid dates and unknown/non-UTC offsets. Leap seconds are not supported by Python datetime and fail closed. Symbolic return resolves only in first 50 owned results; otherwise fail closed (no auto-execute); full navigation/pagination across modules remains H00 integration residue.
- CI uses a disposable PostgreSQL 16 service bound to loopback, database ama_h05_test, synthetic fixture-only credential. The dedicated PG test exercises owner isolation, replay, persistence on reopening a new service instance. It does not constitute migration execution, PG concurrency certification, or production evidence. Without H05_TEST_DATABASE_URL that dedicated test skips; CI provides it explicitly.

R005 retains R004 evidence and aligns with CONTRACT.v2.WIRE.json. The two focused tests cover historical timestamp fidelity and each of the five read-port session boundaries. They do not certify H02's actual persistence or H00 composition.
