"""Loopback-only fixture composition, never import into production."""
import json, os
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from html import escape
from secrets import compare_digest
from sqlalchemy import create_engine, insert
from rio_pey_codi.ama_h01 import build_router, initialize, stores, offers, row

ROOT=Path(__file__).resolve().parents[4]
FIX=json.loads((ROOT/"docs/ama/parallel/r001/FIXTURES.json").read_text())
PRINCIPALS={p["user_id"]:p for p in FIX["principals"]}
# Explicit test-only cookie identities. Not a login or production authority.
CSRF_FIXTURE_SESSIONS={"h01-session-a":("test-seller-a","h01-token-a"),"h01-session-b":("test-seller-b","h01-token-b")}
def make_app(url, seed=False, csrf_fixture=False):
    engine=create_engine(url)
    initialize(engine)
    if seed:
        with engine.begin() as u:
            for p in FIX["principals"]:
                for m in p["merchant_ids"]:
                    if not row(u,stores,merchant_id=m):
                        u.execute(insert(stores).values(merchant_id=m,owner_id=p["user_id"],name="Tienda ficticia",description="",revision=1))
            for o in FIX["offers"]:
                if not row(u,offers,offer_id=o["offer_id"]):
                    v=dict(o);v["stock"]=v.pop("stock_available");v.update(held=0,sku=o["offer_id"])
                    u.execute(insert(offers).values(**v))
    def principal(request:Request):
        if csrf_fixture:
            session=CSRF_FIXTURE_SESSIONS.get(request.cookies.get("h01_fixture_session"))
            if request.method not in ("GET","HEAD","OPTIONS"):
                if not session: raise HTTPException(401,"fixture session required")
                if not compare_digest(request.headers.get("X-CSRF-Token",""),session[1]):
                    raise HTTPException(403,"fixture csrf denied")
            return PRINCIPALS[session[0]] if session else PRINCIPALS[None]
        return PRINCIPALS.get(request.headers.get("X-AMA-Test-Principal"),PRINCIPALS[None])
    def orders(p,x,u): return {"items":[FIX["order"]]}
    app=FastAPI()
    if csrf_fixture:
        @app.get("/api/ama/v1/seller/ui",include_in_schema=False)
        def fixture_document(request:Request):
            session=CSRF_FIXTURE_SESSIONS.get(request.cookies.get("h01_fixture_session"))
            document=(ROOT/"source/app/rio_pey_codi/static/ama/h01/index.html").read_text()
            if session:
                document=document.replace("<script>",'<meta name="csrf-token" content="'+escape(session[1],quote=True)+'"><script>',1)
            return HTMLResponse(document,headers={"Cache-Control":"no-store"})
    app.include_router(build_router(ports={"h01.uow":engine.begin,"orders.list":orders},principal_dependency=principal))
    return app,engine
def factory():
    if os.environ.get("AMA_H01_TEST_ONLY")!="1": raise RuntimeError("fixture harness disabled")
    return make_app(os.environ["AMA_H01_DB"],seed=False,csrf_fixture=os.environ.get("AMA_H01_CSRF_FIXTURE")=="1")[0]
