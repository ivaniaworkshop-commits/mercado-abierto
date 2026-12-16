"""Isolated test composition; never imported by product router."""
import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from rio_pey_codi.models import database, User
from rio_pey_codi.identity import AccountService, EmailConfig, Mailer, router_for
from rio_pey_codi.ama_h05 import H05Base, build_router, make_principal_dependency

HERE = Path(__file__).resolve()
FIXTURE = HERE.parents[4] / "docs/ama/parallel/r001/FIXTURES.json"
STATIC = HERE.parents[2] / "rio_pey_codi/static/ama/h05"

def make_app(db_path, *, cookie_secure=False):
    fixture = json.loads(FIXTURE.read_text())
    assert fixture["mode"] == "TEST_ONLY"
    sessions = database("sqlite:///" + str(db_path), auto_create=True)
    H05Base.metadata.create_all(sessions.kw["bind"])
    mailer = Mailer(EmailConfig(mode="memory"))
    accounts = AccountService(sessions, mailer, cookie_secure=cookie_secure, self_signup_no_email=False)
    grants = {}
    principal = make_principal_dependency(accounts, grants=lambda uid: grants.get(uid, {}))

    def alias(p):
        with sessions() as db:
            user = db.get(User, p["user_id"])
            # Server lookup; actual random IDs remain the real principal.
            return {"a@example.com": "test-buyer-a", "b@example.com": "test-buyer-b"}.get(user.email)

    def read_list(kind):
        def read(p, payload, uow):
            row = fixture[kind]
            return {"items": [row] if row["owner_id"] == alias(p) else [], "next_cursor": None}
        return read

    def order(p, payload, uow):
        row = fixture["order"]
        if row["owner_id"] != alias(p) or row["order_id"] != payload["order_id"]:
            raise HTTPException(404, "Not found")
        return row

    ports = {"account.service": accounts, "orders.list": read_list("order"),
             "orders.get": order, "wishes.list": read_list("wish"),
             "rfq.list": read_list("rfq"), "carts.list": read_list("cart")}
    app = FastAPI()
    @app.middleware("http")
    async def private_cache(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    app.include_router(router_for(accounts))
    app.include_router(build_router(ports=ports, principal_dependency=principal))
    app.mount("/ama/h05", StaticFiles(directory=STATIC, html=True), name="h05")
    return app, sessions, mailer, grants, ports
