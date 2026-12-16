"""H04 isolated RFQ router; no live provider or payment calls."""
from datetime import datetime, timezone
from copy import deepcopy
from hashlib import sha256
import json
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictBool
from sqlalchemy import MetaData, Table, Column, String, Integer, JSON, select, insert, update
from sqlalchemy.exc import IntegrityError

metadata = MetaData()
rfqs = Table("ama_h04_rfq", metadata, Column("id", String(64), primary_key=True),
             Column("revision", Integer, nullable=False), Column("body", JSON, nullable=False))
receipts = Table("ama_h04_receipt", metadata, Column("key", String(64), primary_key=True),
                 Column("digest", String(64), nullable=False), Column("body", JSON, nullable=False))
MAX_MINOR = 9_000_000_000_000_000

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")
class Requested(Strict):
    requested_product_id: str = Field(min_length=1, max_length=100)
    qty: StrictInt = Field(gt=0, le=1000000)
    spec: str = Field(min_length=1, max_length=500)
    unit: str | None = Field(default=None, max_length=50)
class RequestBody(Strict):
    lines: list[Requested] = Field(min_length=1, max_length=100)
    deadline: datetime
    delivery_mode: str = Field(min_length=1, max_length=50)
    expected_revision: StrictInt | None = Field(default=None, ge=1)
class Revision(Strict):
    expected_revision: StrictInt = Field(ge=1)
class QuoteLine(Strict):
    requested_product_id: str
    offer_id: str
    expected_revision: StrictInt = Field(ge=1)
    qty: StrictInt = Field(gt=0, le=1000000)
    unit: str = Field(min_length=1, max_length=50)
    price_minor: StrictInt = Field(gt=0, le=MAX_MINOR)
class OfferBody(Revision):
    merchant_id: str
    lines: list[QuoteLine] = Field(min_length=1, max_length=100)
    lead_days: StrictInt = Field(ge=0, le=365)
    valid_until: datetime
    logistics: str = Field(min_length=1, max_length=500)
    logistics_minor: StrictInt = Field(ge=0, le=MAX_MINOR)
class Award(Revision):
    offer_id: str
    offer_revision: StrictInt = Field(ge=1)
    confirmed: StrictBool
class Clarification(Revision):
    offer_id: str
    text: str = Field(min_length=1, max_length=500)

def deny(status, detail):
    raise HTTPException(status, detail)

def val(principal, key):
    return principal.get(key) if isinstance(principal, dict) else getattr(principal, key, None)

def actor(p):
    if not val(p, "is_authenticated") or not val(p, "user_id"):
        deny(401, "session required")
    return val(p, "user_id")

def owner(p, r):
    if actor(p) != r["owner_id"]:
        deny(403, "not owner")

def seller(p, merchant):
    actor(p)
    if "SELLER" not in (val(p, "roles") or []) or merchant not in (val(p, "merchant_ids") or []):
        deny(403, "not merchant")

def utc(d):
    if d.tzinfo is None:
        deny(422, "UTC timestamp required")
    return d.astimezone(timezone.utc)

def iso(d):
    return utc(d).isoformat().replace("+00:00", "Z")

def expired(value, now):
    return utc(datetime.fromisoformat(value.replace("Z","+00:00"))) <= now

def hash_json(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False).encode()).hexdigest()

def public(r):
    return {k:r[k] for k in ("rfq_id","revision","request_revision","lines","deadline","delivery_mode","state")}

def projection(p, r):
    if val(p,"is_authenticated") and val(p,"user_id") == r["owner_id"]:
        return r
    if r["state"] not in ("OPEN","AWARDED"):
        deny(404,"unavailable")
    result=public(r)
    merchants = (val(p,"merchant_ids") or []) if val(p,"is_authenticated") and "SELLER" in (val(p,"roles") or []) else []
    if merchants:
        result["offers"]=[o for o in r["offers"] if o["merchant_id"] in merchants]
    return result

def read_view(r, now):
    """Derived read state only: no write, revision or receipt change."""
    if r["state"] == "OPEN" and expired(r["deadline"], now):
        return {**r, "state": "EXPIRED"}
    return r

def list_rfq(p, payload, uow, *, now=None):
    """Frozen rfq.list port; explicit scope and stable cursor."""
    scope=payload.get("scope")
    limit=payload.get("limit",20)
    cursor=payload.get("cursor") or ""
    if scope not in ("own","public") or type(limit) is not int or not 1 <= limit <= 100 or not isinstance(cursor,str):
        deny(422,"invalid listing")
    uid=actor(p) if scope=="own" else None
    if now is None: deny(503,"shared RFQ clock required")
    now=utc(now)
    rows=uow.execute(select(rfqs.c.body).where(rfqs.c.id > cursor).order_by(rfqs.c.id)).scalars()
    items=[]
    for r in rows:
        view=read_view(r,now)
        if scope=="own" and r["owner_id"]==uid:
            items.append(view)
        elif scope=="public" and view["state"]=="OPEN":
            items.append(public(view))
        if len(items)>limit:
            break
    return {"items":items[:limit],"next_cursor":items[limit-1]["rfq_id"] if len(items)>limit else None}

def build_router(*, ports, principal_dependency):
    """H00 injects h04.session_factory (SQLAlchemy Session factory) and shared h04.clock.
    principal_dependency MUST enforce session and CSRF on mutating requests.
    """
    router=APIRouter(prefix="/api/ama/v1/rfq")
    def session():
        factory=ports.get("h04.session_factory")
        if factory is None: deny(503,"H04 database not wired")
        return factory()
    def clock():
        fn=ports.get("h04.clock")
        if not callable(fn): deny(503,"shared RFQ clock required")
        return utc(fn())
    def port(name,p,payload,s):
        fn=ports.get(name)
        if fn is None: deny(503,"dependency unavailable: "+name)
        response=fn(p,payload,s)
        if not isinstance(response,dict): deny(503,"invalid dependency response")
        return response
    def read(s,rid):
        r=s.execute(select(rfqs.c.body).where(rfqs.c.id==rid)).scalar_one_or_none()
        if r is None: deny(404,"unavailable")
        return r
    def active(r,now):
        if r["state"]!="OPEN" or expired(r["deadline"],now): deny(409,"RFQ closed or expired")
    def validate_request(b,now):
        if utc(b.deadline)<=now: deny(422,"deadline elapsed")
        if len({x.requested_product_id for x in b.lines})!=len(b.lines): deny(422,"duplicate requested product")
        return dict(lines=[x.model_dump(mode="json") for x in b.lines],deadline=iso(b.deadline),delivery_mode=b.delivery_mode)
    def mutate(p,key,action,b,rid,operation):
        uid=actor(p)
        if not key or len(key)>128: deny(422,"Idempotency-Key required")
        if action=="offer": seller(p,b.merchant_id)
        digest=hash_json([rid,b.model_dump(mode="json")])
        k=hash_json([uid,action,key])
        try:
            with session() as s, s.begin():
                prior=s.execute(select(receipts).where(receipts.c.key==k)).mappings().one_or_none()
                if prior:
                    if prior["digest"]!=digest: deny(409,"idempotency mismatch")
                    return prior["body"]
                s.execute(insert(receipts).values(key=k,digest=digest,body={}))
                r=read(s,rid) if rid else None
                if r is not None:
                    if uid != r["owner_id"] and r["state"] not in ("OPEN","AWARDED"):
                        deny(404,"unavailable")
                    if action in ("edit","publish","cancel","accept"):
                        owner(p,r)
                    elif action=="offer" and uid==r["owner_id"]:
                        deny(403,"self offer")
                    elif action=="clarify" and uid!=r["owner_id"]:
                        merchants=val(p,"merchant_ids") or []
                        target=next((o for o in r["offers"] if o["offer_id"]==b.offer_id and o["merchant_id"] in merchants),None)
                        if target is None or "SELLER" not in (val(p,"roles") or []): deny(404,"offer unavailable")
                    expected=b.expected_revision
                    if expected!=r["revision"]: deny(409,"stale RFQ revision")
                    # CAS acquires a write lock before external draft port; rollback on failure.
                    count=s.execute(update(rfqs).where(rfqs.c.id==rid,rfqs.c.revision==expected).values(revision=expected+1)).rowcount
                    if count!=1: deny(409,"concurrent RFQ update")
                result=operation(s,r,clock(),k)
                if r is None:
                    s.execute(insert(rfqs).values(id=result["rfq_id"],revision=1,body=result))
                else:
                    result["revision"]=expected+1
                    s.execute(update(rfqs).where(rfqs.c.id==rid).values(body=result))
                response=projection(p,result) if val(p,"user_id")!=result["owner_id"] else result
                s.execute(update(receipts).where(receipts.c.key==k).values(body=response))
                return response
        except IntegrityError:
            # A concurrent identical receipt may have committed; never repeat side effects.
            with session() as s:
                prior=s.execute(select(receipts).where(receipts.c.key==k)).mappings().one_or_none()
                if prior and prior["digest"]==digest and prior["body"]: return prior["body"]
            deny(409,"concurrent or duplicate operation")

    @router.get("")
    def listing(scope:str="public", cursor:str="",limit:int=20,p=Depends(principal_dependency)):
        with session() as s: return list_rfq(p,dict(scope=scope,cursor=cursor,limit=limit),s,now=clock())
    @router.get("/{rid}")
    def detail(rid:str,p=Depends(principal_dependency)):
        with session() as s: return read_view(projection(p,read(s,rid)),clock())
    @router.post("")
    def create(b:RequestBody,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            if "BUYER" not in (val(p,"roles") or []): deny(403,"buyer required")
            if b.expected_revision is not None: deny(422,"unexpected revision")
            return dict(rfq_id=uuid4().hex,owner_id=actor(p),revision=1,request_revision=1,state="DRAFT",offers=[],history=[],award=None,**validate_request(b,n))
        return mutate(p,key,"create",b,None,op)
    @router.put("/{rid}")
    def edit(rid:str,b:RequestBody,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            owner(p,r)
            if r["state"] not in ("DRAFT","OPEN"): deny(409,"not editable")
            r["history"].append({**public(r),"event":"EDIT"})
            r.update(validate_request(b,n))
            r["request_revision"]+=1
            for o in r["offers"]:
                if o["state"]=="OFFERED": o["state"]="STALE"
            return r
        return mutate(p,key,"edit",b,rid,op)
    @router.post("/{rid}/publish")
    def publish(rid:str,b:Revision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            owner(p,r)
            if r["state"]!="DRAFT" or expired(r["deadline"],n): deny(409,"not publishable")
            r["state"]="OPEN"
            return r
        return mutate(p,key,"publish",b,rid,op)
    @router.post("/{rid}/cancel")
    def cancel(rid:str,b:Revision,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            owner(p,r)
            if r["state"] not in ("DRAFT","OPEN"): deny(409,"award or terminal state")
            r["state"]="CANCELLED"
            for o in r["offers"]:
                if o["state"]=="OFFERED": o["state"]="CANCELLED"
            return r
        return mutate(p,key,"cancel",b,rid,op)
    def catalog_check(p,line,merchant,s):
        c=port("catalog.get_offer",p,{"offer_id":line["offer_id"]},s)
        if c.get("offer_id")!=line["offer_id"] or c.get("merchant_id")!=merchant or c.get("published") is not True:
            deny(409,"catalog offer unavailable")
        if c.get("revision")!=line["expected_revision"] or c.get("unit")!=line["unit"] or type(c.get("stock_available")) is not int or c["stock_available"]<line["qty"]:
            deny(409,"catalog revision/unit/stock conflict")
    @router.post("/{rid}/offers")
    def offer(rid:str,b:OfferBody,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            seller(p,b.merchant_id)
            active(r,n)
            if actor(p)==r["owner_id"]: deny(403,"self offer")
            if utc(b.valid_until)<=n or utc(b.valid_until)>utc(datetime.fromisoformat(r["deadline"].replace("Z","+00:00"))): deny(422,"invalid validity")
            requested={x["requested_product_id"]:x for x in r["lines"]}
            lines=[x.model_dump(mode="json") for x in b.lines]
            # Full award only: exactly one line per requested item, no duplicate catalog offer.
            if len(lines)!=len(requested) or {x["requested_product_id"] for x in lines}!=set(requested) or len({x["offer_id"] for x in lines})!=len(lines): deny(422,"full coverage required")
            for line in lines:
                q=requested[line["requested_product_id"]]
                if line["qty"]!=q["qty"] or (q["unit"] and line["unit"]!=q["unit"]): deny(422,"quantity/unit mismatch")
                catalog_check(p,line,b.merchant_id,s)
            total=sum(x["qty"]*x["price_minor"] for x in lines)+b.logistics_minor
            if total>MAX_MINOR: deny(422,"amount overflow")
            prev=[o for o in r["offers"] if o["merchant_id"]==b.merchant_id]
            for o in prev:
                if o["state"]=="OFFERED": o["state"]="SUPERSEDED"
            r["offers"].append(dict(offer_id=uuid4().hex,merchant_id=b.merchant_id,revision=max([o["revision"] for o in prev],default=0)+1,request_revision=r["request_revision"],lines=lines,lead_days=b.lead_days,valid_until=iso(b.valid_until),logistics=b.logistics,logistics_minor=b.logistics_minor,total_minor=total,state="OFFERED",clarifications=[]))
            return r
        return mutate(p,key,"offer",b,rid,op)
    def find_offer(r,oid):
        o=next((x for x in r["offers"] if x["offer_id"]==oid),None)
        if o is None: deny(404,"offer unavailable")
        return o
    @router.post("/{rid}/clarifications")
    def clarify(rid:str,b:Clarification,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            active(r,n)
            o=find_offer(r,b.offer_id)
            if actor(p)!=r["owner_id"]: seller(p,o["merchant_id"])
            if o["state"]!="OFFERED" or expired(o["valid_until"],n): deny(409,"offer unavailable")
            o["clarifications"].append(dict(side="BUYER" if actor(p)==r["owner_id"] else "SELLER",text=b.text,at=iso(n)))
            return r
        return mutate(p,key,"clarify",b,rid,op)
    @router.post("/{rid}/accept")
    def accept(rid:str,b:Award,p=Depends(principal_dependency),key:str|None=Header(None,alias="Idempotency-Key")):
        def op(s,r,n,k):
            owner(p,r)
            active(r,n)
            if not b.confirmed: deny(422,"explicit confirmation required")
            o=find_offer(r,b.offer_id)
            if o["state"]!="OFFERED" or o["revision"]!=b.offer_revision or o["request_revision"]!=r["request_revision"] or expired(o["valid_until"],n): deny(409,"stale or expired offer")
            ordered=sorted(o["lines"],key=lambda x:x["offer_id"])
            if len({x["offer_id"] for x in ordered})!=len(ordered): deny(409,"duplicate stored offer")
            for line in ordered: catalog_check(p,line,o["merchant_id"],s)
            lines=[dict(offer_id=x["offer_id"],qty=x["qty"],expected_revision=x["expected_revision"],
                        unit_price_minor=x["price_minor"],line_total_minor=x["qty"]*x["price_minor"]) for x in ordered]
            merchandise=sum(x["line_total_minor"] for x in lines)
            if merchandise+o["logistics_minor"]!=o["total_minor"] or not 0<merchandise<=MAX_MINOR:
                deny(409,"inconsistent stored quote")
            # Ratified CONTRACT.v2.WIRE: canonical merchandise snapshot, logistics separate.
            # Full accepted commercial total and logistics remain in the H04 award.
            snapshot=dict(award_id=k,award_revision=r["revision"]+1,quote_id=o["offer_id"],
                          quote_revision=o["revision"],currency="MXN",quote_total_minor=merchandise,lines=lines)
            for x in r["offers"]:
                if x["state"]=="OFFERED": x["state"]="ACCEPTED" if x is o else "NOT_AWARDED"
            r["state"]="AWARDED"
            r["revision"]=snapshot["award_revision"]
            r["award"]=dict(offer_id=o["offer_id"],offer_revision=o["revision"],total_minor=o["total_minor"],
                            logistics_minor=o["logistics_minor"],merchandise_total_minor=merchandise,
                            price_snapshot=snapshot,pricing_bridge="V2_PENDING",policy="FULL_ONLY")
            # Stage provenance inside caller-owned transaction after CAS; no commit.
            # The trusted adapter can verify it with this same uow. Any failure rolls all back.
            s.execute(update(rfqs).where(rfqs.c.id==rid).values(body=r))
            expected_snapshot_hash=hash_json(snapshot)
            order=port("orders.create_draft",p,dict(origin_type="RFQ",origin_id=rid,operation_id=k,**deepcopy(snapshot)),s)
            if order.get("state")!="DRAFT" or not isinstance(order.get("order_id"),str) or not order["order_id"] or type(order.get("revision")) is not int or order["revision"]<1: deny(503,"invalid draft response")
            if (order.get("award_id")!=k or order.get("currency")!="MXN" or
                type(order.get("merchandise_total_minor")) is not int or order["merchandise_total_minor"]!=merchandise or
                not isinstance(order.get("price_snapshot"),dict) or hash_json(order["price_snapshot"])!=expected_snapshot_hash):
                deny(503,"v2 draft price snapshot mismatch")
            r["award"].update(order_id=order["order_id"],order_state="DRAFT",order_revision=order["revision"],pricing_bridge="V2_SNAPSHOT_MATCH")
            return r
        return mutate(p,key,"accept",b,rid,op)
    @router.get("/{rid}/fulfillment")
    def fulfillment(rid:str,p=Depends(principal_dependency)):
        with session() as s:
            r=read(s,rid)
            owner(p,r)
            if not r["award"]: deny(404,"no award")
            order=port("orders.get",p,{"order_id":r["award"]["order_id"]},s)
            if order.get("order_id")!=r["award"]["order_id"] or not isinstance(order.get("state"),str) or not order["state"] or type(order.get("revision")) is not int or order["revision"]<1: deny(503,"invalid order response")
            return {"award":r["award"],"order":{k:order[k] for k in ("order_id","state","revision") if k in order},"live":"NOT_OBSERVED"}
    return router
