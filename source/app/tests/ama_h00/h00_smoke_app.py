"""H00 composition smoke only. Never imported by product app; no providers, no payment adapters."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
from html import escape
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import insert, select, exists, event, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.exc import SQLAlchemyError
from uuid import uuid4
from urllib.parse import quote
from rio_pey_codi.models import database, Base
from rio_pey_codi.identity import AccountService, EmailConfig, Mailer, router_for
from rio_pey_codi import ama_h01 as h01, ama_h02 as h02, ama_h03 as h03, ama_h04 as h04, ama_h05 as h05

ROOT = Path(__file__).resolve().parents[4]
STATIC = Path(h01.__file__).parent / "static" / "ama"
def make_smoke_app(*, enable_checkout=False, pg_test=False, pg_gate_probe=None, resume_schema=None, pg_sql_migrations=False):
    if pg_sql_migrations is True and pg_test is not True:
        raise RuntimeError('SQL migration fixture requires PostgreSQL')
    if resume_schema is not None and (pg_test is not True or not re.fullmatch(r'ama_h00_[0-9a-f]{32}',resume_schema)):
        raise RuntimeError('invalid isolated resume schema')
    gate_label=ContextVar('ama_h00_pg_gate_label',default=None)
    # No caller DSN. PG is explicitly restricted to the disposable localhost CI service.
    tmp = TemporaryDirectory(prefix="ama-h00-test-")
    if pg_test is True:
        if os.environ.get("H00_PG_TEST") != "1":
            raise RuntimeError("explicit isolated PG test required")
        dsn="postgresql+psycopg://ama:ama@127.0.0.1:5432/ama_h00_test"
        admin=database(dsn,auto_create=False).kw["bind"]
        if inspect(admin).get_table_names(schema="public"):
            admin.dispose()
            raise RuntimeError("PG fixture public schema must be empty")
        schema=resume_schema or "ama_h00_"+uuid4().hex
        with admin.begin() as conn:
            if conn.exec_driver_sql("SELECT current_database()").scalar_one()!="ama_h00_test":
                raise RuntimeError("wrong fixture database")
            if resume_schema is None:
                conn.exec_driver_sql('CREATE SCHEMA "'+schema+'"')
            elif schema not in inspect(conn).get_schema_names():
                raise RuntimeError("resume schema absent")
        admin.dispose()
        # Each case has its own generated namespace; CI service disposal removes them.
        sessions=database(dsn+"?options="+quote("-csearch_path="+schema,safe=""),auto_create=False)
        engine=sessions.kw["bind"]
        if resume_schema is None:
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
                label=gate_label.get()
                if pg_gate_probe is not None and label:
                    pg_gate_probe("before",label,connection)
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(65100, 7001)")
                if pg_gate_probe is not None and label:
                    pg_gate_probe("after",label,connection)
        domain_sessions = sessionmaker(engine, class_=DomainSession, expire_on_commit=False)
    fixture = json.loads((ROOT / "docs/ama/parallel/r001/FIXTURES.json").read_text())
    if fixture["mode"] != "TEST_ONLY":
        raise RuntimeError("fixture required")
    if resume_schema is None:
        if pg_sql_migrations is True:
            from h00_migrations import apply_chain
            apply_chain(engine,ROOT)
        else:
            h01.initialize(engine)
            for metadata in (h02.metadata, h03.metadata, h04.metadata, h05.H05Base.metadata):
                metadata.create_all(engine)
        with sessions.begin() as db:
            if pg_sql_migrations is not True:
                db.execute(insert(h03.lock).values(id=1))
            for p in fixture["principals"]:
                for merchant in p["merchant_ids"]:
                    db.execute(insert(h01.stores).values(merchant_id=merchant, owner_id=p["user_id"], name="Tienda ficticia", description="", revision=1))
            for offer in fixture["offers"]:
                values = dict(offer)
                values["stock"] = values.pop("stock_available")
                values.update(held=0, sku=offer["offer_id"])
                db.execute(insert(h01.offers).values(**values))
    else:
        expected=set().union(*(set(md.tables) for md in (Base.metadata,h01.metadata,h02.metadata,h03.metadata,h04.metadata,h05.H05Base.metadata)))
        if not expected.issubset(set(inspect(engine).get_table_names(schema=schema))):
            raise RuntimeError('resume schema incomplete; no automatic repair')
    mailer = Mailer(EmailConfig(mode="memory"))
    accounts = AccountService(sessions, mailer, cookie_secure=True, self_signup_no_email=False)
    grants = {}
    principal = h05.make_principal_dependency(accounts, grants=lambda uid: grants.get(uid, {}))
    def public_principal(request: Request):
        try:
            return principal(request)
        except HTTPException as e:
            # Guest fallback only for exact public read endpoints. All other routes fail closed.
            public = request.url.path in {"/api/ama/v1/seller/catalog", "/api/ama/v1/buyer/catalog", "/api/ama/v1/wish/list", "/api/ama/v1/rfq", "/api/ama/v1/buyer/session"}
            if e.status_code == 401 and request.method == "GET" and public and not request.cookies.get("rio_sid"):
                return {"user_id":None,"roles":[],"merchant_ids":[],"is_authenticated":False}
            raise
    operation_clock = ContextVar("ama_h00_clock", default=None)
    def clock():
        slot=operation_clock.get()
        if slot is None:
            return datetime.now(timezone.utc)
        if not slot:
            slot.append(datetime.now(timezone.utc))
        return slot[0]
    def unavailable(*args, **kwargs):
        raise HTTPException(503, "v2 composition gate closed")
    ports = {"h01.uow":domain_sessions.begin,"h01.clock":clock,"h02.uow":domain_sessions.begin,"h02.clock":clock,
        "h02.sandbox_enabled":enable_checkout is True,"h02.simulation_enabled":False,
        "h03.session_factory":domain_sessions,"h03.mode":"TEST_ONLY","h03.cart_snapshot":unavailable,
        "h04.session_factory":domain_sessions,"h04.clock":clock,"account.service":accounts}
    buyer_ports=h02.Buyer(ports).order_ports()
    ports.update(buyer_ports)
    ports.update(h01.catalog_ports(clock, reverse_authorize=buyer_ports["h02.reverse_authorization"]))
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
    def authorize_award(p,b,s):
        if s is None or enable_checkout is not True:
            raise HTTPException(503,"RFQ bridge closed")
        rid=b["origin_id"]
        row=s.execute(select(h04.rfqs).where(h04.rfqs.c.id==rid).with_for_update()).mappings().first()
        if not row:
            raise HTTPException(404,"award unavailable")
        r=row["body"]
        if r["owner_id"]!=h02.actor(p) or r["state"]!="AWARDED":
            raise HTTPException(403,"award not authorized")
        award=r.get("award") or {}
        snap=award.get("price_snapshot")
        if (award.get("pricing_bridge")!="V2_PENDING" or not isinstance(snap,dict)
                or h04.hash_json(snap)!=h04.hash_json(b["price_snapshot"])
                or row["revision"]!=r["revision"] or snap["award_revision"]!=r["revision"]):
            raise HTTPException(409,"award provenance mismatch")
        quote=next((q for q in r["offers"] if q["offer_id"]==snap["quote_id"]),None)
        if (not quote or quote["state"]!="ACCEPTED" or quote["revision"]!=snap["quote_revision"]
                or quote["request_revision"]!=r["request_revision"]):
            raise HTTPException(409,"quote provenance mismatch")
        lines=[dict(offer_id=x["offer_id"],qty=x["qty"],expected_revision=x["expected_revision"],
                    unit_price_minor=x["price_minor"],line_total_minor=x["qty"]*x["price_minor"])
               for x in sorted(quote["lines"],key=lambda x:x["offer_id"])]
        if (h04.hash_json(lines)!=h04.hash_json(snap["lines"]) or snap["currency"]!="MXN"
                or sum(x["line_total_minor"] for x in lines)!=snap["quote_total_minor"]
                or award["merchandise_total_minor"]!=snap["quote_total_minor"]
                or award["logistics_minor"]!=quote["logistics_minor"]
                or award["total_minor"]!=quote["total_minor"]
                or quote["total_minor"]!=snap["quote_total_minor"]+quote["logistics_minor"]):
            raise HTTPException(409,"award amount mismatch")
        expiry=min(datetime.fromisoformat(x.replace("Z","+00:00")) for x in (r["deadline"],quote["valid_until"]))
        if expiry<=clock():
            raise HTTPException(409,"award expired")
        return {"authorized":True,"owner_id":r["owner_id"],"origin_id":rid,
                "price_snapshot":deepcopy(snap),"expires_at":expiry.isoformat()}
    if enable_checkout is True:
        ports["h02.authorize_rfq_award"]=authorize_award
        ports["h03.cart_snapshot"]=buyer_ports["cart_snapshot"]
    else:
        ports["orders.create_draft"]=unavailable
        ports["h02.authorize_rfq_award"]=unavailable
    # H05 v2 owns its endpoint read session; no coordinator fallback wrapper.
    app = FastAPI(title="AMA H00 TEST ONLY", docs_url=None, redoc_url=None, openapi_url=None)
    @app.middleware("http")
    async def cache_control(request, call_next):
        token=operation_clock.set([])
        gate_token=gate_label.set(request.headers.get("X-H00-Test-Gate") if pg_test is True and pg_gate_probe is not None else None)
        try:
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            gate_label.reset(gate_token)
            operation_clock.reset(token)
    app.state.h00_test_sessions = sessions
    app.state.h00_test_schema = schema if pg_test is True else None
    app.state.h00_test_grants = grants
    app.include_router(router_for(accounts))
    for module in (h01,h02,h03,h04):
        app.include_router(module.build_router(ports=ports,principal_dependency=public_principal))
    app.include_router(h05.build_router(ports=ports,principal_dependency=principal))
    @app.get("/", response_class=HTMLResponse)
    def home():
        return "<h1>AMA · sandbox de composición</h1><p>V2, pruebas aisladas; no producción ni pagos.</p>" + "".join(f'<p><a href="/ama/{h}/">{h}</a></p>' for h in ("h01","h02","h03","h04","h05"))
    @app.get("/ama/{module}/", response_class=HTMLResponse)
    @app.get("/ama/{module}/index.html", response_class=HTMLResponse)
    def module_page(module: str, request: Request):
        if module not in ("h01","h02","h03","h04","h05"):
            raise HTTPException(404,"unknown module")
        token=None
        try:
            accounts.session(request)
            token=accounts.session_csrf(request)
        except HTTPException as exc:
            if exc.status_code!=401:
                raise
        source=(STATIC/module/"index.html").read_text(encoding="utf-8")
        # The original worker files remain byte-identical. Only H00 serves the
        # authenticated per-document token, never a session cookie or fixture authority.
        if token is not None:
            source=source.replace('<meta charset="utf-8">','<meta charset="utf-8"><meta name="csrf-token" content="'+escape(token,quote=True)+'">',1)
        return HTMLResponse(source,headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff"})
    app.mount("/ama", StaticFiles(directory=STATIC, html=True), name="ama")
    def close():
        engine.dispose()
        tmp.cleanup()
    return app, mailer, close
