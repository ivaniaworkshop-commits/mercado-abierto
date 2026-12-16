"""H00 composition smoke only. Never imported by product app; no providers, no payment adapters."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import insert, select, exists, event, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.exc import SQLAlchemyError
from uuid import uuid4
from rio_pey_codi.models import database, Base
from rio_pey_codi.identity import AccountService, EmailConfig, Mailer, router_for
from rio_pey_codi import ama_h01 as h01, ama_h02 as h02, ama_h03 as h03, ama_h04 as h04, ama_h05 as h05

ROOT = Path(__file__).resolve().parents[4]
STATIC = Path(h01.__file__).parent / "static" / "ama"
def make_smoke_app(*, enable_checkout=False, pg_test=False):
    # No caller DSN. PG is explicitly restricted to the disposable localhost CI service.
    tmp = TemporaryDirectory(prefix="ama-h00-test-")
    if pg_test is True:
        if os.environ.get("H00_PG_TEST") != "1":
            raise RuntimeError("explicit isolated PG test required")
        sessions = database("postgresql+psycopg://ama:ama@127.0.0.1:5432/ama_h00_test", auto_create=False)
        engine = sessions.kw["bind"]
        if inspect(engine).get_table_names():
            engine.dispose()
            raise RuntimeError("PG fixture database must be empty")
        Base.metadata.create_all(engine)
    else:
        sessions = database("sqlite:///" + str(Path(tmp.name) / "ama.sqlite"), auto_create=True)
        engine = sessions.kw["bind"]
    domain_sessions = sessions
    if pg_test is True:
        # Candidate coarse serialization: first statement in every domain transaction,
        # before worker-local locks. Identity sessions stay separate and never call domains.
        class DomainSession(Session):
            pass
        @event.listens_for(DomainSession, "after_begin")
        def domain_gate(session, transaction, connection):
            if transaction.parent is None:
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(65100, 7001)")
        domain_sessions = sessionmaker(engine, class_=DomainSession, expire_on_commit=False)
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
    ports = {"h01.uow":domain_sessions.begin,"h01.clock":clock,"h02.uow":domain_sessions.begin,"h02.clock":clock,
        "h02.sandbox_enabled":enable_checkout is True,"h02.simulation_enabled":False,
        "h03.session_factory":domain_sessions,"h03.mode":"TEST_ONLY","h03.cart_snapshot":unavailable,
        "h04.session_factory":domain_sessions,"h04.clock":clock,"account.service":accounts}
    ports.update(h01.catalog_ports(clock))
    ports.update(h02.Buyer(ports).order_ports())
    ports.update(h03.build_read_ports(session_factory=domain_sessions))
    ports["rfq.list"] = lambda p,b,s: h04.list_rfq(p,b,s,now=clock())
    if enable_checkout is True:
        original_obligations = ports["wishes.obligations"]
        def obligations(p, payload, s):
            # Test-only bridge across admitted V1 schemas. Never convert arbitrary 404 into zero.
            if s is None:
                raise HTTPException(503, "caller transaction required")
            who = h02.actor(p)
            try:
                h02.read(s, payload["cart_id"], "cart", who, True)
                wish = s.execute(select(h03.wishes).where(h03.wishes.c.cart_id == payload["cart_id"])).mappings().first()
                # An orphan anywhere means the ledger association is not trustworthy.
                for table in (h03.ledger, h03.contributions, h03.cases, h03.excess_movements):
                    orphan = s.execute(select(table.c.wish_id).where(~exists(select(h03.wishes.c.id).where(h03.wishes.c.id == table.c.wish_id))).limit(1)).first()
                    if orphan:
                        raise HTTPException(503, "obligation integrity unknown")
                if wish is None:
                    return {"pending_minor":0,"confirmed_minor":0,"unapplied_minor":0,"has_open_case":False}
                if wish["owner_id"] != who:
                    raise HTTPException(503, "obligation ownership inconsistent")
                return original_obligations(p, payload, s)
            except SQLAlchemyError:
                raise HTTPException(503, "obligation dependency unavailable")
        def synthetic_logistics(p, b, s):
            if s is None or b.get("delivery_mode") not in {"PICKUP", "DELIVERY"} or b.get("synthetic_destination_id") not in {"test-destination-a", "test-destination-b"}:
                raise HTTPException(422, "synthetic delivery required")
            groups=sorted({line["merchant_id"] for line in b["lines"]})
            return {"quote_id":uuid4().hex,"groups":groups,"cost_minor":0 if b["delivery_mode"]=="PICKUP" else 2500*len(groups),
                    "expires_at":(clock()+timedelta(minutes=5)).isoformat(),"revision":1,"mode":"SIMULATED"}
        ports["wishes.obligations"] = obligations
        ports["logistics.quote"] = synthetic_logistics
    # V1 H04 pricing cannot preserve accepted price; deny even if called by valid actor.
    ports["orders.create_draft"] = unavailable
    ports["h02.authorize_rfq"] = unavailable
    # H05 v2 owns its endpoint read session; no coordinator fallback wrapper.
    app = FastAPI(title="AMA H00 TEST ONLY", docs_url=None, redoc_url=None, openapi_url=None)
    @app.middleware("http")
    async def cache_control(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    app.state.h00_test_sessions = sessions
    app.include_router(router_for(accounts))
    for module in (h01,h02,h03,h04):
        app.include_router(module.build_router(ports=ports,principal_dependency=public_principal))
    app.include_router(h05.build_router(ports=ports,principal_dependency=principal))
    @app.get("/", response_class=HTMLResponse)
    def home():
        return "<h1>AMA · sandbox de composición</h1><p>V1, pruebas aisladas; no producción ni pagos.</p>" + "".join(f'<p><a href="/ama/{h}/">{h}</a></p>' for h in ("h01","h02","h03","h04","h05"))
    app.mount("/ama", StaticFiles(directory=STATIC, html=True), name="ama")
    def close():
        engine.dispose()
        tmp.cleanup()
    return app, mailer, close
