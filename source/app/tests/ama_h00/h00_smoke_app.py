"""H00 composition smoke only. Never imported by product app; no providers, no payment adapters."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from datetime import datetime, timezone
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import insert, select
from rio_pey_codi.models import database
from rio_pey_codi.identity import AccountService, EmailConfig, Mailer, router_for
from rio_pey_codi import ama_h01 as h01, ama_h02 as h02, ama_h03 as h03, ama_h04 as h04, ama_h05 as h05

ROOT = Path(__file__).resolve().parents[4]
STATIC = Path(h01.__file__).parent / "static" / "ama"
def make_smoke_app():
    # New ephemeral SQLite file every instance. No caller DSN, no production wiring.
    tmp = TemporaryDirectory(prefix="ama-h00-test-")
    sessions = database("sqlite:///" + str(Path(tmp.name) / "ama.sqlite"), auto_create=True)
    engine = sessions.kw["bind"]
    fixture = json.loads((ROOT / "docs/ama/parallel/r001/FIXTURES.json").read_text())
    if fixture["mode"] != "TEST_ONLY":
        raise RuntimeError("fixture required")
    h01.initialize(engine)
    for metadata in (h02.metadata, h03.metadata, h04.metadata, h05.H05Base.metadata):
        metadata.create_all(engine)
    with sessions.begin() as db:
        db.execute(insert(h03.lock).values(id=1))
        for p in fixture["principals"]:
            for merchant in p["merchant_ids"]:
                db.execute(insert(h01.stores).values(merchant_id=merchant, owner_id=p["user_id"], name="Tienda ficticia", description="", revision=1))
        for offer in fixture["offers"]:
            values = dict(offer)
            values["stock"] = values.pop("stock_available")
            values.update(held=0, sku=offer["offer_id"])
            db.execute(insert(h01.offers).values(**values))
    mailer = Mailer(EmailConfig(mode="memory"))
    accounts = AccountService(sessions, mailer, cookie_secure=True, self_signup_no_email=False)
    principal = h05.make_principal_dependency(accounts)
    def public_principal(request: Request):
        try:
            return principal(request)
        except HTTPException as e:
            # Guest fallback only for exact public read endpoints. All other routes fail closed.
            public = request.url.path in {"/api/ama/v1/seller/catalog", "/api/ama/v1/buyer/catalog", "/api/ama/v1/wish/list", "/api/ama/v1/rfq", "/api/ama/v1/buyer/session"}
            if e.status_code == 401 and request.method == "GET" and public and not request.cookies.get("rio_sid"):
                return {"user_id":None,"roles":[],"merchant_ids":[],"is_authenticated":False}
            raise
    def clock():
        return datetime.now(timezone.utc)
    def unavailable(*args, **kwargs):
        raise HTTPException(503, "v2 composition gate closed")
    ports = {"h01.uow":sessions.begin,"h01.clock":clock,"h02.uow":sessions.begin,"h02.clock":clock,
        "h02.sandbox_enabled":False,"h02.simulation_enabled":False,
        "h03.session_factory":sessions,"h03.mode":"TEST_ONLY","h03.cart_snapshot":unavailable,
        "h04.session_factory":sessions,"h04.clock":clock,"account.service":accounts}
    ports.update(h01.catalog_ports(clock))
    ports.update(h02.Buyer(ports).order_ports())
    ports.update(h03.build_read_ports(session_factory=sessions))
    ports["rfq.list"] = lambda p,b,s: h04.list_rfq(p,b,s,now=clock())
    # V1 H04 pricing cannot preserve accepted price; deny even if called by valid actor.
    ports["orders.create_draft"] = unavailable
    ports["h02.authorize_rfq"] = unavailable
    # H05 v1 invokes read ports with None. Scope wrapper ONLY for H05's endpoint-owned read operation.
    def account_read(fn):
        def read(p,b,uow):
            if uow is not None:
                return fn(p,b,uow)
            with sessions() as s:
                return fn(p,b,s)
        return read
    account_ports = dict(ports)
    for name in ("orders.get","orders.list","wishes.list","rfq.list"):
        account_ports[name] = account_read(ports[name])
    app = FastAPI(title="AMA H00 TEST ONLY", docs_url=None, redoc_url=None, openapi_url=None)
    @app.middleware("http")
    async def cache_control(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    app.include_router(router_for(accounts))
    for module in (h01,h02,h03,h04):
        app.include_router(module.build_router(ports=ports,principal_dependency=public_principal))
    app.include_router(h05.build_router(ports=account_ports,principal_dependency=principal))
    @app.get("/", response_class=HTMLResponse)
    def home():
        return "<h1>AMA · sandbox de composición</h1><p>V1, pruebas aisladas; no producción ni pagos.</p>" + "".join(f'<p><a href="/ama/{h}/">{h}</a></p>' for h in ("h01","h02","h03","h04","h05"))
    app.mount("/ama", StaticFiles(directory=STATIC, html=True), name="ama")
    def close():
        engine.dispose()
        tmp.cleanup()
    return app, mailer, close
