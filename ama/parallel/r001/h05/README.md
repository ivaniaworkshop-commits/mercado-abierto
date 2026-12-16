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

Integration: mount existing identity router once; inject `ports["account.service"]` and `make_principal_dependency(accounts, grants=trusted_server_callback)` into `build_router`. Mount static directory at /ama/h05; H00 updates package-data and shared navigation. Apply proposed SQL via coordinated migrations, do not use create_all in production. Existing auth endpoints retain existing rate limiting, token rotation, session controls and mail policies.

Ports: identity.principal via make_principal_dependency; orders.list/get, wishes.list, rfq.list per frozen contract. carts.list is proposed read-only extension (not frozen); absence returns 503. Fixture aliases live only in tests; production grants, provider email, integrated ports, PostgreSQL execution, consent/retention/deletion policy and production security review are not certified. No actual accounts, real data, secret access, external payment, deployment or main.
