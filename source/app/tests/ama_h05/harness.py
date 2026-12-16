"""Isolated test composition; never imported by product router."""
import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient as ASGITestClient
from sqlalchemy.engine import make_url
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from rio_pey_codi.models import database, User
from rio_pey_codi.identity import AccountService, EmailConfig, Mailer, router_for
from rio_pey_codi.ama_h05 import H05Base, build_router, make_principal_dependency

HERE = Path(__file__).resolve()
FIXTURE = HERE.parents[4] / "docs/ama/parallel/r001/FIXTURES.json"
STATIC = HERE.parents[2] / "rio_pey_codi/static/ama/h05"

class TestClient(ASGITestClient):
    __test__ = False
    def __init__(self, app, **kwargs):
        kwargs.setdefault("base_url", "http://127.0.0.1")
        kwargs.setdefault("client", ("127.0.0.1", 50000))
        super().__init__(app, **kwargs)

def make_app(db_path, *, cookie_secure=False, database_url=None):
    fixture = json.loads(FIXTURE.read_text())
    assert fixture["mode"] == "TEST_ONLY"
    if database_url is not None:
        parsed = make_url(database_url)
        if (parsed.host not in ("127.0.0.1", "localhost", "::1") or parsed.database != "ama_h05_test"
                or parsed.get_backend_name() != "postgresql"):
            raise ValueError("Only isolated local H05 PostgreSQL test database allowed")
    sessions = database(database_url or "sqlite:///" + str(db_path), auto_create=True)
    H05Base.metadata.create_all(sessions.kw["bind"])
    mailer = Mailer(EmailConfig(mode="memory"))
    accounts = AccountService(sessions, mailer, cookie_secure=cookie_secure, self_signup_no_email=False)
    grants = {}
    principal = make_principal_dependency(accounts, grants=lambda uid: grants.get(uid, {}),
                                          allow_insecure_loopback_test=not cookie_secure)

    def alias(p, uow):
        assert uow is not None
        user = uow.get(User, p["user_id"])
        # Server lookup; actual random IDs remain the real principal.
        return {"a@example.com": "test-buyer-a", "b@example.com": "test-buyer-b"}.get(user.email)

    def read_list(kind):
        def read(p, payload, uow):
            row = fixture[kind]
            return {"items": [row] if row["owner_id"] == alias(p, uow) else [], "next_cursor": None}
        return read

    def order(p, payload, uow):
        row = fixture["order"]
        if row["owner_id"] != alias(p, uow) or row["order_id"] != payload["order_id"]:
            raise HTTPException(404, "Not found")
        return row

    def cart_list(p, payload, uow):
        assert payload["scope"] == "own"
        if payload["cursor"] is not None:
            raise HTTPException(422, "Unknown fixture cursor")
        row = fixture["cart"]
        items = []
        if row["owner_id"] == alias(p, uow):
            items.append({"cart_id": row["cart_id"], "name": "Carrito ficticio", "state": "DRAFT",
                          "revision": row["revision"], "line_count": len(row["lines"]),
                          "updated_at": "2026-12-15T00:00:00Z"})
        return {"items": items, "next_cursor": None}

    ports = {"account.service": accounts, "orders.list": read_list("order"),
             "orders.get": order, "wishes.list": read_list("wish"),
             "rfq.list": read_list("rfq"), "carts.list": cart_list}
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
