"""TEST-ONLY isolated fixture server. Run on loopback, never expose publicly."""
import json
import os
from pathlib import Path
from copy import deepcopy
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import sessionmaker
from rio_pey_codi.ama_h03 import build_router, metadata, lock

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = json.loads((ROOT / "docs/ama/parallel/r001/FIXTURES.json").read_text())
UI = ROOT / "source/app/rio_pey_codi/static/ama/h03"

def make_app(url, fixture=None):
    fixture = deepcopy(FIXTURES if fixture is None else fixture)
    if fixture.get("mode") != "TEST_ONLY":
        raise ValueError("fixture required")
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
    metadata.create_all(engine)
    with engine.begin() as s:
        if not s.execute(select(lock).where(lock.c.id == 1)).first():
            s.execute(insert(lock).values(id=1))
    factory = sessionmaker(engine)
    principals = {p["user_id"]:p for p in fixture["principals"]}
    guest = principals[None]
    def principal(request:Request):
        uid = request.headers.get("X-H03-Test-Actor")
        if uid is not None and uid not in principals:
            raise HTTPException(401,"unknown_fixture_actor")
        if request.method not in {"GET","HEAD","OPTIONS"} and request.headers.get("X-H03-Test-CSRF") != "test-only":
            raise HTTPException(403,"fixture_csrf_required")
        return principals.get(uid,guest)
    def cart(p, payload, uow):
        if payload["cart_id"] != fixture["cart"]["cart_id"]:
            raise HTTPException(404,"fixture_cart_missing")
        return deepcopy(fixture["cart"])
    def offer(p,payload,uow):
        for o in fixture["offers"]:
            if o["offer_id"] == payload["offer_id"]: return deepcopy(o)
        raise HTTPException(503,"fixture_offer_missing")
    def order(p,payload,uow):
        if payload["order_id"] != fixture["order"]["order_id"] or p["user_id"] != fixture["order"]["owner_id"]:
            raise HTTPException(404,"fixture_order_missing")
        return deepcopy(fixture["order"])
    def simulate(p,payload,uow):
        assert payload["subject_type"] == "CONTRIBUTION"
        return {"simulation_id":"sim-"+payload["operation_id"],"state":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED"}
    app=FastAPI()
    app.state.engine=engine
    app.state.fixture=fixture
    app.state.factory=factory
    app.include_router(build_router(ports={"h03.mode":"TEST_ONLY","h03.session_factory":factory,
        "h03.cart_snapshot":cart,"catalog.get_offer":offer,"orders.get":order,"payment.simulate":simulate},
        principal_dependency=principal))
    app.mount("/h03",StaticFiles(directory=UI,html=True),name="h03")
    return app

if __name__ == "__main__":
    import uvicorn
    url = os.environ.get("H03_TEST_DATABASE_URL")
    if not url or os.environ.get("H03_TEST_MODE") != "1":
        raise SystemExit("Set H03_TEST_MODE=1 and an isolated H03_TEST_DATABASE_URL")
    uvicorn.run(make_app(url),host="127.0.0.1",port=8073)
