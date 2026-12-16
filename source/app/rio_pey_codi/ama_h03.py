"""AMA H03 isolated sandbox. No real settlement, account or external provider."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from uuid import uuid4
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import (MetaData, Table, Column, String, Integer, BigInteger,
                        JSON, select, insert, update, text, event, DDL)
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)
PREFIX = "/api/ama/v1/wish"
metadata = MetaData()
lock = Table("ama_h03_lock", metadata, Column("id", Integer, primary_key=True))
wishes = Table("ama_h03_wishes", metadata,
    Column("id", String(80), primary_key=True),
    Column("cart_id", String(80), nullable=False, unique=True),
    Column("owner_id", String(80), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("state", String(24), nullable=False),
    Column("draft", JSON, nullable=False),
    Column("publication_id", String(80)))
publications = Table("ama_h03_publications", metadata,
    Column("id", String(80), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("snapshot", JSON, nullable=False))
ledger = Table("ama_h03_ledger", metadata,
    Column("id", String(80), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("contribution_id", String(80), nullable=False),
    Column("actor_id", String(80), nullable=False),
    Column("offer_id", String(80), nullable=False),
    Column("kind", String(24), nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("created_at", String(40), nullable=False))
# Enforce append-only ledger on databases created by the isolated harness.
event.listen(ledger, "after_create", DDL(
    "CREATE TRIGGER ama_h03_ledger_no_update BEFORE UPDATE ON ama_h03_ledger BEGIN SELECT RAISE(ABORT, 'append_only'); END"
).execute_if(dialect="sqlite"))
event.listen(ledger, "after_create", DDL(
    "CREATE TRIGGER ama_h03_ledger_no_delete BEFORE DELETE ON ama_h03_ledger BEGIN SELECT RAISE(ABORT, 'append_only'); END"
).execute_if(dialect="sqlite"))
event.listen(ledger, "after_create", DDL(
    "CREATE OR REPLACE FUNCTION ama_h03_ledger_immutable() RETURNS trigger LANGUAGE plpgsql AS $h03$ BEGIN RAISE EXCEPTION 'append_only'; END; $h03$"
).execute_if(dialect="postgresql"))
event.listen(ledger, "after_create", DDL(
    "CREATE TRIGGER ama_h03_ledger_immutable BEFORE UPDATE OR DELETE ON ama_h03_ledger FOR EACH ROW EXECUTE FUNCTION ama_h03_ledger_immutable()"
).execute_if(dialect="postgresql"))
contributions = Table("ama_h03_contributions", metadata,
    Column("id", String(80), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("actor_id", String(80), nullable=False),
    Column("publication_id", String(80), nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("allocation", JSON, nullable=False),
    Column("state", String(24), nullable=False),
    Column("simulation_id", String(80)))
cases = Table("ama_h03_cases", metadata,
    Column("id", String(80), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("kind", String(24), nullable=False),
    Column("state", String(24), nullable=False),
    Column("detail", JSON, nullable=False))
excess_movements = Table("ama_h03_excess_movements", metadata,
    Column("movement_id", String(80), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("source_contribution_id", String(80), nullable=False),
    Column("case_id", String(80), nullable=False, unique=True),
    Column("amount_minor", BigInteger, nullable=False))
idem = Table("ama_h03_idempotency", metadata,
    Column("actor_id", String(80), primary_key=True),
    Column("action", String(120), primary_key=True),
    Column("key", String(100), primary_key=True),
    Column("digest", String(64), nullable=False),
    Column("response", JSON, nullable=False))

remediation = Table("ama_h03_remediation", metadata,
    Column("id", String(64), primary_key=True),
    Column("wish_id", String(80), nullable=False),
    Column("publication_ref", String(64), nullable=False),
    Column("reason", String(32), nullable=False),
    Column("state", String(24), nullable=False),
    Column("reviewed_revision", Integer),
    Column("corrected_revision", Integer),
    Column("resolved_revision", Integer))

def publication_ref(w):
    # A digest of the pointer (not of private content); no untrusted raw pointer in queue.
    return digest(w["publication_id"])

def remediation_open(s, wid):
    return remediation.c.wish_id == wid, remediation.c.state != "RESOLVED"

def fail(code, reason):
    raise HTTPException(code, reason)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def one(s, table, predicate):
    return s.execute(select(table).where(predicate)).mappings().first()

def principal_value(p, field, default=None):
    return p.get(field, default) if isinstance(p, dict) else getattr(p, field, default)

def actor(p):
    uid = principal_value(p, "user_id")
    if not principal_value(p, "is_authenticated", False) or not uid:
        fail(401, "session_required")
    return uid

def operator(p):
    uid = actor(p)
    if "OPERATOR" not in principal_value(p, "roles", []):
        fail(403, "operator_required")
    return uid

def privacy_category(value):
    """Port of R020B's context-specific classifier; not exhaustive PII detection."""
    s = unicodedata.normalize("NFKC", value)
    s = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in s)
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", s)
    s = re.sub(r"[\u2044\u2215\uFF0F]", "/", s)
    s = re.sub(r"\s", " ", s)
    if re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+",s): return "email"
    if re.search(r"(?<![A-Z0-9])[A-Z]{4}\d{6}[A-Z]{6}[A-Z0-9]\d(?![A-Z0-9])",s,re.I): return "curp"
    if re.search(r"(?:^|[^a-záéíóúñ])(?:tel(?:[ée]fono)?|contacto|cel(?:ular)?|whatsapp)[.: \-]*(?:folio\s*:?\s*)?\+?\(?\d",s,re.I): return "telephone"
    if re.search(r"\bfolio\s*:?\s*[A-Z0-9-]+[ ,;:()\-]*(?:tel(?:[ée]fono)?|contacto|cel(?:ular)?|whatsapp)\b",s,re.I): return "telephone"
    def mask(m): return "#"*len(m.group())
    def folio(m):
        t=m.group(1)
        if (t.isdecimal() and not re.match(r"\s+\d",s[m.end():])) or (re.search(r"[A-Z]",t,re.I) and "-" in t): return mask(m)
        return m.group()
    s=re.sub(r"\bfolio\s*:?\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)(?![\w-])",folio,s,flags=re.I)
    s=re.sub(r"\bisbn\s*:?\s*([0-9][0-9-]*[0-9X])(?![\w-])",
             lambda m:mask(m) if re.fullmatch(r"(?:\d{9}[\dX]|\d{13})",m.group(1).replace("-",""),re.I) else m.group(),s,flags=re.I)
    s=re.sub(r"\b(?:\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b",mask,s)
    s=re.sub(r"[$€£]\s*\d(?:[\d,.]*\d)?(?:\s*(?:MXN|pesos)\b)?|\b\d+(?:[,.]\d+)*\s*(?:MXN|pesos)\b",mask,s,flags=re.I)
    s=re.sub(r"\bcantidades\s*:\s*\d{2}(?: +\d{2}){4}(?!\d| +\d)",mask,s,flags=re.I)
    for m in re.finditer(r"\+?\(?\d+(?:[ ./()\-]+\d+)*",s):
        if sum(c.isdigit() for c in m.group())>=10: return "telephone"
    return None

def safe_text(value):
    category=privacy_category(value)
    if category: fail(422,"possible_pii:"+category)
    # Additional fail-closed protections for H03 server (not R020B parity claims).
    if any(unicodedata.category(c) == "Cf" for c in value):
        fail(422,"unsafe_public_text")
    return value.strip()

# Until H00 privacy review, public output is limited to exact synthetic literals.
# A classifier PASS is not permission to publish user-authored text.
_TEST_PUBLIC_TEXT = {
    "title": ("Deseo de ejemplo",),
    "story": ("Lectura ficticia", "Proyecto de lectura de ejemplo", "Texto borrador no visible"),
    "note": ("", "Nota ficticia"),
}
_TEST_OFFER_NAMES = {"test-offer-a": "Producto ficticio A", "test-offer-b": "Producto ficticio B"}

def require_fixture_public_snapshot(snap):
    """Fail closed for new and previously stored snapshots, including read ports."""
    if not isinstance(snap, dict) or set(snap) != {
        "wish_id", "title", "story", "beneficiary", "lines", "target_minor", "cart_revision"
    }:
        fail(409, "privacy_review_required")
    if (not isinstance(snap["wish_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", snap["wish_id"])
        or snap["title"] not in _TEST_PUBLIC_TEXT["title"]
        or snap["story"] not in _TEST_PUBLIC_TEXT["story"]
        or snap["beneficiary"] not in ("self", "other")
        or type(snap["target_minor"]) is not int or type(snap["cart_revision"]) is not int
        or not isinstance(snap["lines"], list) or not snap["lines"]):
        fail(409, "privacy_review_required")
    for line in snap["lines"]:
        if not isinstance(line, dict) or set(line) != {
            "offer_id", "name", "qty", "price_minor", "offer_revision", "note"
        }:
            fail(409, "privacy_review_required")
        if (not isinstance(line["offer_id"], str) or line["offer_id"] not in _TEST_OFFER_NAMES
            or line["name"] != _TEST_OFFER_NAMES[line["offer_id"]]
            or line["note"] not in _TEST_PUBLIC_TEXT["note"]
            or any(type(line[k]) is not int for k in ("qty", "price_minor", "offer_revision"))):
            fail(409, "privacy_review_required")

def validated_publication(s, w):
    if w["state"] != "PUBLISHED_TEST":
        fail(404, "wish_unavailable")
    if not w["publication_id"]:
        fail(503, "publication_missing")
    pub = one(s, publications, (publications.c.id == w["publication_id"]) &
              (publications.c.wish_id == w["id"]))
    if not pub:
        fail(503, "publication_missing")
    require_fixture_public_snapshot(pub["snapshot"])
    if pub["snapshot"]["wish_id"] != w["id"]:
        fail(409, "privacy_review_required")
    return pub

def skip_incompatible_publication(exc, w):
    """Only record-local validation failures may be skipped. Never log text or PII."""
    if (exc.status_code, exc.detail) not in {
        (409, "privacy_review_required"), (503, "publication_missing")
    }:
        return False
    wid = w["id"]
    safe_id = wid if isinstance(wid, str) and re.fullmatch(r"[0-9a-f]{32}", wid) else "invalid-id"
    logger.warning("h03_public_snapshot_excluded wish_id=%s reason=%s", safe_id, exc.detail)
    return True

class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
class Draft(Body):
    expected_revision: StrictInt = Field(ge=0)
    cart_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=120)
    story: str = Field(min_length=1, max_length=500)
    beneficiary: Literal["self", "other"]
    consent: StrictBool
    notes: dict[str, str] = Field(default_factory=dict)
class Publish(Body):
    expected_revision: StrictInt = Field(ge=1)
    preview_token: str
    confirm: Literal[True]
class Revision(Body):
    expected_revision: StrictInt = Field(ge=1)
class Review(Revision):
    amount_minor: StrictInt = Field(gt=0, le=10**12)
    offer_id: str | None = None
class Payment(Revision):
    contribution_id: str
    confirm: Literal[True]
class Report(Revision):
    reason: Literal["PRIVACY", "MISLEADING", "OTHER"]
class ExcessObservation(Revision):
    movement_id: str = Field(min_length=1,max_length=80,pattern=r"^sim-[a-zA-Z0-9-]+$")
    contribution_id: str
    amount_minor: StrictInt = Field(gt=0,le=10**12)
class ExcessDecision(Revision):
    case_id: str
    decision: Literal["RETURN_REQUESTED","HOLD","REVIEW_REASSIGNMENT"]
    target_offer_id: str|None = None
    amount_minor: StrictInt = Field(gt=0,le=10**12)
    consent: StrictBool
class Moderate(Revision):
    case_id: str
    decision: Literal["DISMISS", "WITHDRAW"]

def build_router(*, ports, principal_dependency):
    """H00 supplies h03.session_factory, h03.mode=TEST_ONLY, h03.cart_snapshot.
    principal_dependency is server-owned; must enforce CSRF for mutations.
    No fixture authentication or schema initialization in the production router.
    """
    router = APIRouter(prefix=PREFIX)
    def factory():
        if ports.get("h03.mode") != "TEST_ONLY" or not callable(ports.get("h03.session_factory")):
            fail(503, "sandbox_gate_closed")
        return ports["h03.session_factory"]
    def call(name, p, payload, s):
        fn = ports.get(name)
        if not callable(fn):
            fail(503, "dependency_unavailable")
        result = fn(p, payload, s)
        if not isinstance(result, dict):
            fail(503, "invalid_dependency_response")
        return result
    def read(fn):
        with factory()() as s:
            return fn(s)
    def mutate(p, action, key, payload, fn):
        uid = actor(p)
        if not key or len(key) > 100:
            fail(422, "idempotency_key_required")
        fingerprint = digest(payload)
        try:
            with factory().begin() as s:
                if s.bind.dialect.name == "sqlite":
                    s.execute(text("BEGIN IMMEDIATE"))
                if s.execute(select(lock).where(lock.c.id == 1).with_for_update()).first() is None:
                    fail(503, "migration_required")
                old = one(s, idem, (idem.c.actor_id == uid) & (idem.c.action == action) & (idem.c.key == key))
                if old:
                    if old["digest"] != fingerprint:
                        fail(409, "idempotency_payload_mismatch")
                    return old["response"]
                result = fn(s, uid)
                s.execute(insert(idem).values(actor_id=uid, action=action, key=key, digest=fingerprint, response=result))
                return result
        except SQLAlchemyError:
            fail(503, "transaction_unavailable")
    def get(s, wid):
        w = one(s, wishes, wishes.c.id == wid)
        if not w:
            fail(404, "wish_unavailable")
        return w
    def owner(w, uid):
        if w["owner_id"] != uid:
            fail(403, "owner_required")
    def rev(w, expected):
        if w["revision"] != expected:
            fail(409, "stale_revision")
    def move(s, w, **values):
        values["revision"] = w["revision"] + 1
        s.execute(update(wishes).where(wishes.c.id == w["id"]).values(**values))
        return values["revision"]
    def balances(s, wid):
        amounts = {}
        for e in s.execute(select(ledger).where(ledger.c.wish_id == wid)).mappings():
            a = amounts.setdefault(e["offer_id"], {"pending_minor":0, "confirmed_minor":0, "unapplied_minor":0})
            kind, n = e["kind"], e["amount_minor"]
            if kind == "RESERVED": a["pending_minor"] += n
            elif kind == "CONFIRMED": a["pending_minor"] -= n; a["confirmed_minor"] += n
            elif kind == "UNAPPLIED": a["pending_minor"] -= n; a["unapplied_minor"] += n
            elif kind == "EXCESS_UNAPPLIED": a["unapplied_minor"] += n
        return amounts
    def obligations(s, wid):
        rows = balances(s, wid).values()
        result = {k:sum(a[k] for a in rows) for k in ("pending_minor","confirmed_minor","unapplied_minor")}
        result["has_open_case"] = s.execute(select(cases.c.id).where((cases.c.wish_id == wid) & (cases.c.state == "OPEN"))).first() is not None
        return result
    def snapshot(s, p, w):
        d = w["draft"]
        for v in [d["title"],d["story"],*d["notes"].values()]:
            if len(v) > 500: fail(422, "public_text_length")
            safe_text(v)
        if not d["title"].strip() or not d["story"].strip() or not d["consent"]:
            fail(422, "explicit_consent_and_story_required")
        cart = call("h03.cart_snapshot", p, {"cart_id":w["cart_id"]}, s)
        if cart.get("owner_id") != w["owner_id"] or not cart.get("lines"):
            fail(403, "cart_owner_or_lines_required")
        lines = []
        for line in cart["lines"]:
            o = call("catalog.get_offer", p, {"offer_id":line["offer_id"]}, s)
            q, price = line["qty"], o.get("price_minor")
            if type(q) is not int or not 0 < q <= 1000 or type(price) is not int or not 0 < price <= 10**9:
                fail(422, "invalid_catalog_amount")
            if not o.get("published") or o.get("stock_available",0) < q or o.get("revision") != line["expected_revision"]:
                fail(409, "catalog_changed")
            lines.append({"offer_id":o["offer_id"],"name":safe_text(o["name"]), "qty":q,"price_minor":price,
                          "offer_revision":o["revision"],"note":d["notes"].get(o["offer_id"],"")})
        if len({x["offer_id"] for x in lines}) != len(lines) or set(d["notes"]) - {x["offer_id"] for x in lines}:
            fail(422, "invalid_lines_or_notes")
        return {"wish_id":w["id"],"title":d["title"].strip(),"story":d["story"].strip(),
                "beneficiary":d["beneficiary"],"lines":lines,
                "target_minor":sum(x["qty"]*x["price_minor"] for x in lines),"cart_revision":cart["revision"]}
    def public(s, w):
        pub = validated_publication(s,w)
        x = dict(pub["snapshot"])
        x.pop("cart_revision",None)
        x.update(publication_id=pub["id"],revision=w["revision"],state=w["state"],funding=obligations(s,w["id"]))
        return x
    def check_live(s, p, snap):
        for line in snap["lines"]:
            o = call("catalog.get_offer",p,{"offer_id":line["offer_id"]},s)
            if not o.get("published") or o.get("revision") != line["offer_revision"] or o.get("price_minor") != line["price_minor"] or o.get("stock_available",0) < line["qty"]:
                fail(409,"catalog_changed_reconciliation_required")
    def event(s, c, kind):
        for offer, n in c["allocation"].items():
            s.execute(insert(ledger).values(id=uuid4().hex,wish_id=c["wish_id"],contribution_id=c["id"],
                 actor_id=c["actor_id"],offer_id=offer,kind=kind,amount_minor=n,
                 created_at=datetime.now(timezone.utc).isoformat()))
    def withdraw(s,w):
        for c in s.execute(select(contributions).where((contributions.c.wish_id==w["id"]) & (contributions.c.state=="PENDING"))).mappings().all():
            event(s,c,"UNAPPLIED")
            s.execute(update(contributions).where(contributions.c.id==c["id"]).values(state="UNAPPLIED"))
        ob=obligations(s,w["id"])
        if any(ob[k] for k in ("pending_minor","confirmed_minor","unapplied_minor")):
            s.execute(insert(cases).values(id=uuid4().hex,wish_id=w["id"],kind="WITHDRAWAL",state="OPEN",detail=ob))
        return move(s,w,state="PRIVATE",publication_id=None)
    @router.post("/ops/remediation/scan")
    def remediation_scan(p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        operator(p)
        def work(s,uid):
            scanned=created=unrouteable=0
            for w in s.execute(select(wishes).where(wishes.c.state=="PUBLISHED_TEST")).mappings().all():
                scanned+=1
                try:
                    validated_publication(s,w)
                except HTTPException as exc:
                    if not skip_incompatible_publication(exc,w): raise
                    if not isinstance(w["id"],str) or not re.fullmatch(r"[0-9a-f]{32}",w["id"]):
                        unrouteable+=1
                        continue
                    ref=publication_ref(w)
                    rid=digest([w["id"],ref,exc.detail])
                    if not one(s,remediation,remediation.c.id==rid):
                        s.execute(insert(remediation).values(id=rid,wish_id=w["id"],publication_ref=ref,
                                  reason=exc.detail,state="OPEN"))
                        created+=1
            return {"scanned":scanned,"created":created,"unrouteable":unrouteable}
        return mutate(p,"remediation-scan",key,{},work)

    @router.get("/ops/remediation")
    def remediation_queue(p=Depends(principal_dependency)):
        operator(p)
        return read(lambda s:{"items":[dict(x) for x in s.execute(
            select(remediation,wishes.c.revision.label("wish_revision")).select_from(
                remediation.outerjoin(wishes,remediation.c.wish_id==wishes.c.id)).order_by(remediation.c.id)).mappings()]})

    @router.get("/{wid}/remediation")
    def owner_remediation(wid:str,p=Depends(principal_dependency)):
        def work(s):
            w=get(s,wid);owner(w,actor(p))
            return {"items":[{**dict(x),"wish_revision":w["revision"]} for x in s.execute(
                select(remediation).where(remediation.c.wish_id==wid).order_by(remediation.c.id)).mappings()]}
        return read(work)

    def get_remediation(s,w,rid):
        row=one(s,remediation,(remediation.c.id==rid)&(remediation.c.wish_id==w["id"]))
        if not row: fail(404,"remediation_unavailable")
        # Explicit withdrawal may detach an invalid publication, but never substitutes a new one.
        if publication_ref(w)!=row["publication_ref"] and not (w["state"]=="PRIVATE" and w["publication_id"] is None):
            fail(409,"remediation_publication_changed")
        return row

    @router.post("/{wid}/remediation/{rid}/review")
    def remediation_review(wid:str,rid:str,body:Revision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        operator(p)
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            row=get_remediation(s,w,rid)
            if row["state"]!="OPEN": fail(409,"remediation_not_open")
            n=move(s,w)
            s.execute(update(remediation).where(remediation.c.id==rid).values(state="REVIEWED",reviewed_revision=n))
            return {"case_id":rid,"revision":n,"state":"REVIEWED"}
        return mutate(p,"remediation-review:"+digest([wid,rid]),key,body.model_dump(),work)

    @router.post("/{wid}/remediation/{rid}/revalidate")
    def remediation_revalidate(wid:str,rid:str,body:Revision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);owner(w,uid);rev(w,body.expected_revision)
            row=get_remediation(s,w,rid)
            if row["state"]!="CORRECTED" or row["corrected_revision"]!=w["revision"]:
                fail(409,"remediation_correction_required")
            ob=obligations(s,wid)
            if ob["has_open_case"] or any(ob[k] for k in ("pending_minor","confirmed_minor","unapplied_minor")):
                fail(409,"obligations_require_reconciliation")
            require_fixture_public_snapshot(snapshot(s,p,w))
            # Preserve the old publication and ledger. A separate normal preview/publish is required.
            n=move(s,w,state="PRIVATE",publication_id=None)
            s.execute(update(remediation).where(remediation.c.id==rid).values(state="RESOLVED",resolved_revision=n))
            return {"case_id":rid,"revision":n,"state":"RESOLVED","wish_state":"PRIVATE"}
        return mutate(p,"remediation-revalidate:"+digest([wid,rid]),key,body.model_dump(),work)

    @router.post("/draft")
    def draft(body:Draft,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        data=body.model_dump()
        def work(s,uid):
            cart=call("h03.cart_snapshot",p,{"cart_id":body.cart_id},s)
            if cart.get("owner_id")!=uid: fail(403,"cart_owner_required")
            w=one(s,wishes,wishes.c.cart_id==body.cart_id)
            d={k:data[k] for k in ("title","story","beneficiary","consent","notes")}
            if w:
                owner(w,uid);rev(w,body.expected_revision)
                if w["draft"]["beneficiary"] != d["beneficiary"] and d["consent"]:
                    fail(409,"change_beneficiary_then_reattest")
                n=move(s,w,draft=d)
                for row in s.execute(select(remediation).where(
                        remediation.c.wish_id==w["id"],remediation.c.state.in_(("REVIEWED","CORRECTED")))).mappings().all():
                    if row["publication_ref"]==publication_ref(w) or (w["state"]=="PRIVATE" and w["publication_id"] is None):
                        s.execute(update(remediation).where(remediation.c.id==row["id"]).values(state="CORRECTED",corrected_revision=n))
                return {"wish_id":w["id"],"revision":n,"state":w["state"]}
            if body.expected_revision != 0: fail(409,"stale_revision")
            wid=uuid4().hex
            s.execute(insert(wishes).values(id=wid,cart_id=body.cart_id,owner_id=uid,revision=1,state="PRIVATE",draft=d))
            return {"wish_id":wid,"revision":1,"state":"PRIVATE"}
        return mutate(p,"draft",key,data,work)
    @router.get("/{wid}/preview")
    def preview(wid:str,p=Depends(principal_dependency)):
        def work(s):
            w=get(s,wid);owner(w,actor(p))
            ob=obligations(s,wid)
            if ob["has_open_case"] or any(ob[k] for k in ("pending_minor","confirmed_minor","unapplied_minor")):
                fail(409,"obligations_require_reconciliation")
            snap=snapshot(s,p,w)
            return {"snapshot":snap,"revision":w["revision"],"preview_token":digest([w["revision"],snap])}
        return read(work)
    @router.post("/{wid}/publish")
    def publish(wid:str,body:Publish,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);owner(w,uid);rev(w,body.expected_revision)
            ob=obligations(s,wid)
            if ob["has_open_case"] or any(ob[k] for k in ("pending_minor","confirmed_minor","unapplied_minor")):
                fail(409,"obligations_require_reconciliation")
            snap=snapshot(s,p,w)
            if s.execute(select(remediation.c.id).where(*remediation_open(s,wid))).first():
                fail(409,"remediation_required")
            if w["state"]=="PUBLISHED_TEST":
                validated_publication(s,w)  # cannot replace an incompatible snapshot to evade review
            if body.preview_token!=digest([w["revision"],snap]): fail(409,"preview_changed")
            require_fixture_public_snapshot(snap)
            pid=uuid4().hex
            s.execute(insert(publications).values(id=pid,wish_id=wid,snapshot=snap))
            n=move(s,w,state="PUBLISHED_TEST",publication_id=pid)
            return {"wish_id":wid,"publication_id":pid,"revision":n,"state":"PUBLISHED_TEST"}
        return mutate(p,"publish:"+wid,key,body.model_dump(),work)
    @router.get("/list")
    def list_wishes(scope:Literal["public","own"]="public",query:str="",cursor:str|None=None,limit:int=20,p=Depends(principal_dependency)):
        if not 1<=limit<=100: fail(422,"invalid_limit")
        def work(s):
            stmt=select(wishes).order_by(wishes.c.id)
            stmt=stmt.where(wishes.c.owner_id==actor(p)) if scope=="own" else stmt.where(wishes.c.state=="PUBLISHED_TEST")
            if cursor: stmt=stmt.where(wishes.c.id>cursor)
            out=[]
            for w in s.execute(stmt).mappings():
                if scope=="own":
                    a={"wish_id":w["id"],"state":w["state"],"revision":w["revision"],"draft":w["draft"],"funding":obligations(s,w["id"])}
                else:
                    try:
                        a=public(s,w)
                    except HTTPException as exc:
                        if skip_incompatible_publication(exc,w): continue
                        raise
                if query.casefold() in json.dumps(a,ensure_ascii=False).casefold(): out.append(a)
                if len(out)>limit: break
            return {"items":out[:limit],"next_cursor":out[limit-1]["wish_id"] if len(out)>limit else None}
        return read(work)
    @router.get("/obligations/{cart_id}")
    def cart_obligations(cart_id:str,p=Depends(principal_dependency)):
        def work(s):
            w=one(s,wishes,wishes.c.cart_id==cart_id)
            if not w: fail(404,"unknown_obligations")
            owner(w,actor(p));return obligations(s,w["id"])
        return read(work)
    @router.get("/{wid}")
    def detail(wid:str,p=Depends(principal_dependency)):
        return read(lambda s:public(s,get(s,wid)))
    @router.post("/{wid}/review")
    def review(wid:str,body:Review,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            snap=public(s,w);check_live(s,p,snap)
            if snap["funding"]["has_open_case"]: fail(409,"open_case")
            b=balances(s,wid);remaining=body.amount_minor;allocation={}
            for line in snap["lines"]:
                oid=line["offer_id"]
                if body.offer_id is not None and oid!=body.offer_id: continue
                a=b.get(oid,{})
                capacity=line["qty"]*line["price_minor"]-a.get("pending_minor",0)-a.get("confirmed_minor",0)
                n=min(max(0,capacity),remaining)
                if n: allocation[oid]=n;remaining-=n
            if remaining: fail(409,"insufficient_available_balance")
            cid=uuid4().hex
            c={"id":cid,"wish_id":wid,"actor_id":uid,"publication_id":w["publication_id"],
               "amount_minor":body.amount_minor,"allocation":allocation,"state":"PENDING"}
            s.execute(insert(contributions).values(**c));event(s,c,"RESERVED")
            n=move(s,w)
            return {"contribution_id":cid,"revision":n,"state":"PENDING","amount_minor":body.amount_minor,
                    "allocation":allocation,"mode":"SIMULATED_ONLY"}
        return mutate(p,"review:"+wid,key,body.model_dump(),work)
    @router.post("/{wid}/pay")
    def pay(wid:str,body:Payment,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            c=one(s,contributions,contributions.c.id==body.contribution_id)
            if not c or c["wish_id"]!=wid or c["actor_id"]!=uid: fail(404,"contribution_unavailable")
            if c["state"]!="PENDING" or c["publication_id"]!=w["publication_id"]: fail(409,"contribution_not_pending")
            snap=public(s,w);check_live(s,p,snap)
            if snap["funding"]["has_open_case"]: fail(409,"open_case")
            receipt=call("payment.simulate",p,{"subject_type":"CONTRIBUTION","subject_id":c["id"],
                "amount_minor":c["amount_minor"],"operation_id":c["id"]},s)
            if receipt.get("state")!="SIMULATED_ONLY" or receipt.get("bank_settlement")!="NOT_VERIFIED" or not receipt.get("simulation_id"):
                fail(503,"simulation_contract_denied")
            event(s,c,"CONFIRMED")
            s.execute(update(contributions).where(contributions.c.id==c["id"]).values(state="CONFIRMED",simulation_id=receipt["simulation_id"]))
            n=move(s,w)
            return {"contribution_id":c["id"],"revision":n,"state":"CONFIRMED","mode":"SIMULATED_ONLY",
                    "bank_settlement":"NOT_VERIFIED","simulation_id":receipt["simulation_id"],"amount_minor":c["amount_minor"]}
        return mutate(p,"pay:"+wid,key,body.model_dump(),work)
    @router.get("/{wid}/receipt/{cid}")
    def receipt(wid:str,cid:str,p=Depends(principal_dependency)):
        def work(s):
            c=one(s,contributions,contributions.c.id==cid)
            if not c or c["wish_id"]!=wid or c["actor_id"]!=actor(p): fail(404,"contribution_unavailable")
            return {k:c[k] for k in ("id","state","amount_minor","allocation","simulation_id")} | {"mode":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED"}
        return read(work)
    @router.post("/{wid}/withdraw")
    def withdrawal(wid:str,body:Revision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);owner(w,uid);rev(w,body.expected_revision)
            if w["state"]!="PUBLISHED_TEST": fail(409,"not_published")
            n=withdraw(s,w)
            return {"wish_id":wid,"revision":n,"state":"PRIVATE","funding":obligations(s,wid)}
        return mutate(p,"withdraw:"+wid,key,body.model_dump(),work)
    @router.post("/{wid}/report")
    def report(wid:str,body:Report,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision);public(s,w)
            cid=uuid4().hex
            s.execute(insert(cases).values(id=cid,wish_id=wid,kind="REPORT",state="OPEN",detail={"reason":body.reason}))
            return {"case_id":cid,"revision":move(s,w),"state":"OPEN"}
        return mutate(p,"report:"+wid,key,body.model_dump(),work)
    @router.get("/ops/cases")
    def ops_cases(p=Depends(principal_dependency)):
        operator(p)
        return read(lambda s:{"items":[dict(x) for x in s.execute(select(cases)).mappings()]})
    @router.post("/{wid}/moderate")
    def moderate(wid:str,body:Moderate,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        operator(p)
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            c=one(s,cases,cases.c.id==body.case_id)
            if not c or c["wish_id"]!=wid or c["kind"]!="REPORT" or c["state"]!="OPEN": fail(409,"case_unavailable")
            s.execute(update(cases).where(cases.c.id==c["id"]).values(state=body.decision))
            n=withdraw(s,w) if body.decision=="WITHDRAW" and w["state"]=="PUBLISHED_TEST" else move(s,w)
            return {"case_id":c["id"],"revision":n,"state":body.decision}
        return mutate(p,"moderate:"+wid,key,body.model_dump(),work)
    @router.post("/{wid}/excess")
    def observe_excess(wid:str,body:ExcessObservation,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        operator(p)
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            c=one(s,contributions,contributions.c.id==body.contribution_id)
            if not c or c["wish_id"]!=wid or c["state"]!="CONFIRMED": fail(409,"confirmed_simulation_required")
            if one(s,excess_movements,excess_movements.c.movement_id==body.movement_id): fail(409,"movement_already_observed")
            if body.movement_id==c["simulation_id"]: fail(409,"not_distinct_movement")
            case_id=uuid4().hex
            s.execute(insert(excess_movements).values(movement_id=body.movement_id,wish_id=wid,source_contribution_id=c["id"],case_id=case_id,amount_minor=body.amount_minor))
            # Attribute to source contribution for reconciliation only; never available for spending.
            source_offer=next(iter(c["allocation"]))
            s.execute(insert(ledger).values(id=uuid4().hex,wish_id=wid,contribution_id=c["id"],actor_id=c["actor_id"],offer_id=source_offer,
                kind="EXCESS_UNAPPLIED",amount_minor=body.amount_minor,created_at=datetime.now(timezone.utc).isoformat()))
            s.execute(insert(cases).values(id=case_id,wish_id=wid,kind="EXCESS",state="OPEN",detail={"amount_minor":body.amount_minor,"policy":"R005A.DELTA06","decision":"HOLD","bank_settlement":"NOT_VERIFIED"}))
            return {"case_id":case_id,"revision":move(s,w),"state":"OPEN","unapplied_minor":body.amount_minor,"mode":"SIMULATED_ONLY"}
        return mutate(p,"excess:"+wid,key,body.model_dump(),work)
    @router.post("/{wid}/excess-review")
    def excess_review(wid:str,body:ExcessDecision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def work(s,uid):
            w=get(s,wid);rev(w,body.expected_revision)
            e=one(s,excess_movements,excess_movements.c.case_id==body.case_id)
            if not e or e["wish_id"]!=wid: fail(404,"case_unavailable")
            c=one(s,contributions,contributions.c.id==e["source_contribution_id"])
            if c["actor_id"]!=uid: fail(403,"payer_required")
            if body.amount_minor>e["amount_minor"]:fail(409,"amount_exceeds_unapplied")
            d={"amount_minor":e["amount_minor"],"requested_minor":body.amount_minor,"policy":"R005A.DELTA06",
               "decision":body.decision,"consent":body.consent,"bank_settlement":"NOT_VERIFIED","execution":"HOLD"}
            if body.decision=="REVIEW_REASSIGNMENT":
                if not body.consent or not body.target_offer_id:fail(422,"explicit_destination_consent_required")
                o=call("catalog.get_offer",p,{"offer_id":body.target_offer_id},s)
                if not o.get("published") or o.get("stock_available",0)<1:fail(409,"target_unavailable")
                d.update(target_offer_id=o["offer_id"],target_revision=o["revision"],target_price_minor=o["price_minor"],
                         reason="provider_and_other_authorizations_not_accredited",alternative="RETURN_REQUESTED")
            elif body.decision=="RETURN_REQUESTED" and not body.consent:
                fail(422,"explicit_return_consent_required")
            s.execute(update(cases).where(cases.c.id==body.case_id).values(detail=d))
            return {"case_id":body.case_id,"revision":move(s,w),"state":"OPEN","review":d,"mode":"SIMULATED_ONLY"}
        return mutate(p,"excess-review:"+wid,key,body.model_dump(),work)
    @router.get("/{wid}/reconcile")
    def reconcile_view(wid:str,order_id:str|None=None,p=Depends(principal_dependency)):
        def work(s):
            w=get(s,wid);uid=actor(p)
            if w["owner_id"]!=uid and "OPERATOR" not in principal_value(p,"roles",[]): fail(403,"owner_or_operator_required")
            out={"wish_id":wid,"revision":w["revision"],"funding":obligations(s,wid),
                 "cases":[dict(x) for x in s.execute(select(cases).where(cases.c.wish_id==wid)).mappings()],
                 "excess_policy":"R005A.DELTA06","execution":"DENY_REAL"}
            if order_id:
                order=call("orders.get",p,{"order_id":order_id},s)
                if order.get("owner_id")!=w["owner_id"]: fail(403,"order_owner_mismatch")
                out["order"]={k:order[k] for k in ("order_id","state","revision") if k in order}
            return out
        return read(work)
    return router

def build_read_ports(*, session_factory):
    """Read adapters for H00; caller supplies uow and authenticated principal."""
    def obligations_port(principal,payload,uow):
        if uow is None:
            fail(503,"caller_transaction_required")
        w=one(uow,wishes,wishes.c.cart_id==payload["cart_id"])
        if not w or w["owner_id"]!=actor(principal): fail(404,"unknown_obligations")
        amounts={"pending_minor":0,"confirmed_minor":0,"unapplied_minor":0}
        for e in uow.execute(select(ledger).where(ledger.c.wish_id==w["id"])).mappings():
            n=e["amount_minor"]
            if e["kind"]=="RESERVED": amounts["pending_minor"]+=n
            elif e["kind"]=="CONFIRMED": amounts["pending_minor"]-=n;amounts["confirmed_minor"]+=n
            elif e["kind"]=="UNAPPLIED": amounts["pending_minor"]-=n;amounts["unapplied_minor"]+=n
            elif e["kind"]=="EXCESS_UNAPPLIED": amounts["unapplied_minor"]+=n
        amounts["has_open_case"]=uow.execute(select(cases.c.id).where((cases.c.wish_id==w["id"]) & (cases.c.state=="OPEN"))).first() is not None
        return amounts
    def list_port(principal,payload,uow):
        if uow is None: fail(503,"caller_transaction_required")
        scope=payload.get("scope","public");limit=payload.get("limit",20)
        if scope not in {"own","public"} or type(limit) is not int or not 1<=limit<=100: fail(422,"invalid_scope_or_limit")
        stmt=select(wishes).order_by(wishes.c.id)
        stmt=stmt.where(wishes.c.owner_id==actor(principal)) if scope=="own" else stmt.where(wishes.c.state=="PUBLISHED_TEST")
        if payload.get("cursor"):stmt=stmt.where(wishes.c.id>payload["cursor"])
        items=[]
        # Filter before counting page slots; do not truncate the raw candidate set.
        for w in uow.execute(stmt).mappings():
            if scope=="own":
                items.append({"wish_id":w["id"],"state":w["state"],"revision":w["revision"],"title":w["draft"]["title"]})
            else:
                try:
                    pub=validated_publication(uow,w)
                except HTTPException as exc:
                    if skip_incompatible_publication(exc,w): continue
                    raise
                snap={k:v for k,v in pub["snapshot"].items() if k!="cart_revision"}
                items.append(snap | {"publication_id":pub["id"],"revision":w["revision"],"state":w["state"]})
            if len(items)>limit: break
        return {"items":items[:limit],"next_cursor":items[limit-1]["wish_id"] if len(items)>limit else None}
    return {"wishes.obligations":obligations_port,"wishes.list":list_port}
