"""H05 additive router. Authentication remains in existing identity.AccountService.
No sandbox credentials, mailer, fixture mapping or global router registration here.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Integer, String, Text, select, text
from sqlalchemy.orm import DeclarativeBase
from .identity import AccountService

PREFIX = "/api/ama/v1/account"

class H05Base(DeclarativeBase):
    pass

class Address(H05Base):
    __tablename__ = "ama_h05_address"
    id = Column(String(32), primary_key=True)
    owner_id = Column(String(32), nullable=False, index=True)
    label = Column(String(80), nullable=False)
    destination = Column(String(120), nullable=False)
    revision = Column(Integer, nullable=False)

class Ticket(H05Base):
    __tablename__ = "ama_h05_ticket"
    id = Column(String(32), primary_key=True)
    owner_id = Column(String(32), nullable=False, index=True)
    category = Column(String(30), nullable=False)
    message = Column(Text, nullable=False)
    state = Column(String(20), nullable=False)

class Receipt(H05Base):
    __tablename__ = "ama_h05_receipt"
    actor = Column(String(32), primary_key=True)
    action = Column(String(120), primary_key=True)
    key = Column(String(128), primary_key=True)
    digest = Column(String(64), nullable=False)
    result = Column(Text, nullable=False)

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class AddressInput(Strict):
    label: str = Field(min_length=1, max_length=80)
    destination: str = Field(pattern=r"^TEST-[A-Za-z0-9_-]{1,100}$")

class AddressChange(AddressInput):
    expected_revision: int = Field(ge=1)

class Revision(Strict):
    expected_revision: int = Field(ge=1)

class SupportInput(Strict):
    category: Literal["ACCOUNT", "ORDER", "PRIVACY", "OTHER"]
    message: str = Field(min_length=1, max_length=500)

class ReturnInput(Strict):
    target: Literal["ACCOUNT", "CART", "DELIVERY", "WISH"]
    cart_id: str | None = Field(default=None, max_length=128)

def make_principal_dependency(accounts: AccountService, *, grants=None, allow_insecure_loopback_test=False):
    """Trusted server grants callback is optional; absence grants BUYER only.
    Merchant membership is not commercial onboarding. Never accept roles from request.
    """
    if accounts.cookie_secure is not True and allow_insecure_loopback_test is not True:
        raise ValueError("H05 requires Secure session cookies outside explicit loopback tests")
    def principal(request: Request, requires_csrf: bool | None = None):
        if accounts.cookie_secure is not True:
            loopback = {"127.0.0.1", "::1", "localhost"}
            if (allow_insecure_loopback_test is not True or request.url.hostname not in loopback
                    or request.client is None or request.client.host not in loopback):
                raise HTTPException(403, "Insecure session configuration denied")
        csrf = request.method not in {"GET", "HEAD", "OPTIONS"} or bool(requires_csrf)
        info = accounts.session(request, csrf=csrf)
        if not info["verified"]:
            raise HTTPException(403, "Verified account required for AMA")
        merchant_rows = accounts.merchants(info["id"])
        members = {r["id"] for r in merchant_rows if r["role"] in {"owner", "admin"}}
        grant = grants(info["id"]) if grants else {}
        allowed = sorted(members.intersection(grant.get("seller_merchant_ids", [])))
        roles = ["BUYER"] + (["SELLER"] if allowed else [])
        if grant.get("operator") is True:
            # Separate operations identity; do not inherit buyer or seller capability.
            roles, allowed = ["OPERATOR"], []
        return {"user_id": info["id"], "roles": roles, "merchant_ids": allowed,
                "is_authenticated": True}
    principal.account_service = accounts
    principal.allow_insecure_loopback_test = allow_insecure_loopback_test is True
    return principal

def build_router(*, ports, principal_dependency):
    # H00 injects the existing AccountService and SQLAlchemy session factory.
    accounts = ports["account.service"]
    sessions = accounts.Session
    if getattr(principal_dependency, 'account_service', None) is not accounts:
        raise ValueError('H05 requires the actual AccountService principal factory')
    if accounts.cookie_secure is not True and getattr(principal_dependency, 'allow_insecure_loopback_test', False) is not True:
        raise ValueError('H05 requires Secure session cookies')
    def no_store(response: Response):
        response.headers['Cache-Control'] = 'no-store'
    router = APIRouter(prefix=PREFIX, dependencies=[Depends(no_store)])

    def actor(p):
        if not p.get("is_authenticated") or not p.get("user_id"):
            raise HTTPException(401, "Sign in required")
        if "BUYER" not in p.get("roles", []):
            raise HTTPException(403, "Commercial account required")
        return p["user_id"]

    def authenticated(request, p, *, lock=False, db=None):
        raw = accounts.session(request, csrf=request.method not in {"GET", "HEAD", "OPTIONS"})
        if raw["id"] != p.get("user_id") or not raw["verified"]:
            raise HTTPException(403, "Identity mismatch")
        if db is not None:
            accounts._session_access(db, raw, lock=lock)
        return raw

    def write(request, p, action, payload, operation):
        owner = actor(p)
        key = request.headers.get("idempotency-key", "")
        if not 1 <= len(key) <= 128 or len(request.headers.getlist("idempotency-key")) != 1:
            raise HTTPException(422, "Idempotency-Key required")
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        raw = authenticated(request, p)
        with sessions.begin() as db:
            if db.bind.dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            accounts._session_access(db, raw, lock=True)
            prior = db.get(Receipt, (owner, action, key))
            if prior:
                if prior.digest != digest:
                    raise HTTPException(409, "Idempotency conflict")
                return json.loads(prior.result)
            result = operation(db, owner)
            db.add(Receipt(actor=owner, action=action, key=key, digest=digest,
                           result=json.dumps(result, sort_keys=True)))
            return result

    def own_address(db, owner, identifier):
        row = db.get(Address, identifier, with_for_update=True)
        if row is None or row.owner_id != owner:
            raise HTTPException(404, "Address not found")
        return row

    def address_view(row):
        return {"address_id": row.id, "label": row.label, "destination": row.destination,
                "revision": row.revision}

    def call_port(name, p, payload, db):
        actor(p)
        adapter = ports.get(name)
        if adapter is None:
            raise HTTPException(503, "Dependency unavailable")
        # CONTRACT v2 WIRE: endpoint owns this session; adapters must not commit.
        return adapter(p, payload, db)

    def valid_cart_timestamp(value):
        if value is None:
            return True  # historical timestamp unknown, not a synthetic date
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|\+00:00)", value
        ):
            return False
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return False
        return True

    def cart_page(p, db, cursor=None, limit=50):
        data = call_port("carts.list", p, {"scope": "own", "cursor": cursor, "limit": limit}, db)
        fields = ("cart_id", "name", "state", "revision", "line_count", "updated_at")
        if (not isinstance(data, dict) or not isinstance(data.get("items"), list)
                or "next_cursor" not in data or (data["next_cursor"] is not None and not isinstance(data["next_cursor"], str))
                or len(data["items"]) > limit):
            raise HTTPException(503, "Cart projection unavailable")
        items = []
        for row in data["items"]:
            if (not isinstance(row, dict) or not all(k in row for k in fields)
                    or not all(isinstance(row[k], str) for k in ("cart_id", "name", "state"))
                    or type(row["revision"]) is not int or row["revision"] < 1
                    or type(row["line_count"]) is not int or row["line_count"] < 0
                    or not valid_cart_timestamp(row["updated_at"])):
                raise HTTPException(503, "Cart projection unavailable")
            items.append({k: row[k] for k in fields})
        return {"items": items, "next_cursor": data["next_cursor"]}

    @router.get("/principal")
    def principal(p=Depends(principal_dependency)):
        return {k: p[k] for k in ("user_id", "roles", "merchant_ids", "is_authenticated")}

    @router.get("/profile")
    def profile(request: Request, p=Depends(principal_dependency)):
        owner = actor(p)
        raw = authenticated(request, p)
        return {"user_id": owner, "email": raw["email"], "verified": raw["verified"],
                "roles": p["roles"], "merchant_ids": p["merchant_ids"],
                "memberships": accounts.merchants(owner)}

    @router.get("/security")
    def security(request: Request, p=Depends(principal_dependency)):
        authenticated(request, p)
        return {"email_verified": True, "csrf_required": True,
                "session_idle_seconds": 1200, "session_absolute_seconds": 28800,
                "real_payments": False, "privacy": "OWNER_ONLY"}

    @router.get("/addresses")
    def addresses(request: Request, p=Depends(principal_dependency)):
        owner = actor(p)
        authenticated(request, p)
        with sessions() as db:
            return {"items": [address_view(r) for r in db.scalars(
                select(Address).where(Address.owner_id == owner).order_by(Address.id)).all()]}

    @router.post("/addresses")
    def create_address(body: AddressInput, request: Request, p=Depends(principal_dependency)):
        def op(db, owner):
            row = Address(id=uuid.uuid4().hex, owner_id=owner, label=body.label,
                          destination=body.destination, revision=1)
            db.add(row)
            return {"address_id": row.id, "revision": row.revision}
        return write(request, p, "address:create", body.model_dump(), op)

    @router.put("/addresses/{identifier}")
    def update_address(identifier: str, body: AddressChange, request: Request, p=Depends(principal_dependency)):
        def op(db, owner):
            row = own_address(db, owner, identifier)
            if row.revision != body.expected_revision:
                raise HTTPException(409, "Stale revision")
            row.label, row.destination = body.label, body.destination
            row.revision += 1
            return {"address_id": row.id, "revision": row.revision}
        return write(request, p, "address:update:" + identifier, body.model_dump(), op)

    @router.delete("/addresses/{identifier}")
    def delete_address(identifier: str, body: Revision, request: Request, p=Depends(principal_dependency)):
        def op(db, owner):
            row = own_address(db, owner, identifier)
            if row.revision != body.expected_revision:
                raise HTTPException(409, "Stale revision")
            result = {"address_id": row.id, "state": "DELETED"}
            db.delete(row)
            return result
        return write(request, p, "address:delete:" + identifier, body.model_dump(), op)

    @router.get("/orders")
    def orders(p=Depends(principal_dependency)):
        with sessions() as db:
            return call_port("orders.list", p, {"scope": "buyer", "cursor": None, "limit": 50}, db)

    @router.get("/orders/{identifier}")
    def order(identifier: str, p=Depends(principal_dependency)):
        with sessions() as db:
            return call_port("orders.get", p, {"order_id": identifier}, db)

    @router.get("/wishes")
    def wishes(p=Depends(principal_dependency)):
        with sessions() as db:
            return call_port("wishes.list", p, {"scope": "own", "cursor": None, "limit": 50}, db)

    @router.get("/rfqs")
    def rfqs(p=Depends(principal_dependency)):
        with sessions() as db:
            return call_port("rfq.list", p, {"scope": "own", "cursor": None, "limit": 50}, db)

    @router.get("/carts")
    def carts(p=Depends(principal_dependency), cursor: str | None = Query(default=None, min_length=1, max_length=256), limit: int = Query(default=50, ge=1, le=100)):
        with sessions() as db:
            return cart_page(p, db, cursor, limit)

    @router.post("/return")
    def safe_return(body: ReturnInput, p=Depends(principal_dependency)):
        actor(p)
        if body.target != "ACCOUNT":
            if not body.cart_id:
                raise HTTPException(422, "Cart required")
            with sessions() as db:
                data = cart_page(p, db)
            if not any(r.get("cart_id") == body.cart_id for r in data.get("items", [])):
                raise HTTPException(404, "Cart not found")
        elif body.cart_id is not None:
            raise HTTPException(422, "Unexpected cart")
        # No redirect URL, no automatic purchase/publication/contribution.
        return {"target": body.target, "cart_id": body.cart_id, "auto_execute": False}

    @router.get("/help")
    def help_info():
        return {"mode": "SANDBOX", "contact": "Use authenticated test support",
                "privacy": "Do not submit real personal data, credentials or bank details"}

    @router.post("/support")
    def support(body: SupportInput, request: Request, p=Depends(principal_dependency)):
        def op(db, owner):
            row = Ticket(id=uuid.uuid4().hex, owner_id=owner, category=body.category,
                         message=body.message, state="OPEN_TEST")
            db.add(row)
            return {"ticket_id": row.id, "state": row.state}
        return write(request, p, "support:create", body.model_dump(), op)

    @router.get("/support")
    def support_list(p=Depends(principal_dependency)):
        owner = actor(p)
        with sessions() as db:
            return {"items": [{"ticket_id": r.id, "category": r.category, "state": r.state}
                    for r in db.scalars(select(Ticket).where(Ticket.owner_id == owner)).all()]}

    @router.get("/ops")
    def operations(p=Depends(principal_dependency)):
        if p.get("roles") != ["OPERATOR"] or not p.get("is_authenticated"):
            raise HTTPException(403, "Independent operator grant required")
        return {"scope": "SANDBOX_READ_ONLY", "real_operations": False}

    return router
