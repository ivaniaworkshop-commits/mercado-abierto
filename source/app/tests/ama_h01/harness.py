"""Loopback-only fixture composition, never import into production."""
import json, os
from pathlib import Path
from fastapi import FastAPI, Request
from sqlalchemy import create_engine, insert
from rio_pey_codi.ama_h01 import build_router, initialize, stores, offers, row

ROOT=Path(__file__).resolve().parents[4]
FIX=json.loads((ROOT/"docs/ama/parallel/r001/FIXTURES.json").read_text())
PRINCIPALS={p["user_id"]:p for p in FIX["principals"]}
def make_app(url, seed=False):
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
        return PRINCIPALS.get(request.headers.get("X-AMA-Test-Principal"),PRINCIPALS[None])
    def orders(p,x,u): return {"items":[FIX["order"]]}
    app=FastAPI()
    app.include_router(build_router(ports={"h01.uow":engine.begin,"orders.list":orders},principal_dependency=principal))
    return app,engine
def factory():
    if os.environ.get("AMA_H01_TEST_ONLY")!="1": raise RuntimeError("fixture harness disabled")
    return make_app(os.environ["AMA_H01_DB"],seed=False)[0]
