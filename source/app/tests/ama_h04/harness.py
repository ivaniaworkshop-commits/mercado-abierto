"""TEST_ONLY; local fixture app. Never mount in production."""
import json
from pathlib import Path
from datetime import datetime,timezone
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import create_engine, MetaData, Table, Column, String, JSON, select, insert
from sqlalchemy.orm import sessionmaker
from rio_pey_codi.ama_h04 import build_router, metadata, list_rfq, rfqs, hash_json

ROOT=Path(__file__).resolve().parents[4]
FIX=json.loads((ROOT/"docs/ama/parallel/r001/FIXTURES.json").read_text())
BASE=Path(__file__).resolve().parents[2]/"rio_pey_codi/static/ama/h04/index.html"
extra=MetaData()
orders=Table("ama_h04_fixture_order",extra,Column("id",String(64),primary_key=True),Column("body",JSON,nullable=False))

def make_app(url, now=None):
    engine=create_engine(url)
    metadata.create_all(engine)
    extra.create_all(engine)
    factory=sessionmaker(bind=engine)
    app=FastAPI(title="H04 TEST ONLY")
    def principal(request:Request):
        uid=request.headers.get("X-Test-Principal")
        if request.method not in ("GET","HEAD") and request.headers.get("X-Test-CSRF")!="fixture":
            raise HTTPException(403,"fixture CSRF")
        return next((p for p in FIX["principals"] if p["user_id"]==uid), FIX["principals"][-1])
    def catalog(p,payload,uow):
        return next((x for x in FIX["offers"] if x["offer_id"]==payload["offer_id"]),{})
    def draft(p,payload,uow):
        oid=payload["operation_id"]
        keys=("award_id","award_revision","quote_id","quote_revision","currency","quote_total_minor","lines")
        if payload.get("origin_type")!="RFQ" or any(k not in payload for k in keys):
            raise HTTPException(503,"v2 draft required")
        snapshot={k:payload[k] for k in keys}
        staged=uow.execute(select(rfqs.c.body).where(rfqs.c.id==payload["origin_id"])).scalar_one_or_none()
        if (not staged or staged["owner_id"]!=p["user_id"] or staged["state"]!="AWARDED" or
            staged["revision"]!=snapshot["award_revision"] or
            hash_json(staged["award"]["price_snapshot"])!=hash_json(snapshot) or
            snapshot["award_id"]!=oid or snapshot["currency"]!="MXN"):
            raise HTTPException(409,"fixture award provenance")
        if any(type(x["qty"]) is not int or type(x["unit_price_minor"]) is not int or
               type(x["line_total_minor"]) is not int or x["qty"]*x["unit_price_minor"]!=x["line_total_minor"] for x in snapshot["lines"]):
            raise HTTPException(409,"fixture line total")
        ids=[x["offer_id"] for x in snapshot["lines"]]
        if ids!=sorted(set(ids)): raise HTTPException(409,"fixture canonical line order")
        if sum(x["line_total_minor"] for x in snapshot["lines"])!=snapshot["quote_total_minor"]:
            raise HTTPException(409,"fixture quote total")
        existing=uow.execute(select(orders.c.body).where(orders.c.id==oid)).scalar_one_or_none()
        if existing:
            if hash_json(existing["price_snapshot"])!=hash_json(snapshot): raise HTTPException(409,"fixture replay mismatch")
            return existing
        r={"order_id":oid,"state":"DRAFT","revision":1,"owner_id":p["user_id"],"lines":payload["lines"],
           "award_id":oid,"currency":"MXN","merchandise_total_minor":snapshot["quote_total_minor"],"price_snapshot":snapshot}
        uow.execute(insert(orders).values(id=oid,body=r))
        return r
    def get_order(p,payload,uow):
        r=uow.execute(select(orders.c.body).where(orders.c.id==payload["order_id"])).scalar_one_or_none()
        if not r or r["owner_id"]!=p["user_id"]: raise HTTPException(404,"unavailable")
        return r
    def shared_clock():
        return now[0] if now else datetime(2026,12,15,tzinfo=timezone.utc)
    ports={"h04.session_factory":factory,"h04.clock":shared_clock,"catalog.get_offer":catalog,"orders.create_draft":draft,"orders.get":get_order,"rfq.list":lambda p,payload,uow:list_rfq(p,payload,uow,now=shared_clock())}
    app.include_router(build_router(ports=ports,principal_dependency=principal))
    @app.get("/")
    def ui(): return FileResponse(BASE)
    return app,engine,ports
