"""AMA H01 sandbox module. Caller-owned SQLAlchemy transaction for every port."""
import base64, hashlib, json, re, unicodedata
from datetime import datetime, timezone
from copy import deepcopy
from uuid import uuid4
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Header
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from typing import Literal
from sqlalchemy import MetaData, Table, Column, String, Integer, Boolean, Text, ForeignKey, CheckConstraint, select, update, insert

metadata = MetaData()
gate = Table("ama_h01_gate", metadata, Column("id", Integer, primary_key=True), Column("n", Integer, nullable=False))
stores = Table("ama_h01_store", metadata, Column("merchant_id", String(120), primary_key=True), Column("owner_id", String(120), nullable=False), Column("name", String(80), nullable=False), Column("description", Text, nullable=False), Column("revision", Integer, nullable=False))
offers = Table("ama_h01_offer", metadata, Column("offer_id", String(120), primary_key=True), Column("merchant_id", String(120), ForeignKey(stores.c.merchant_id), nullable=False), Column("name", String(80), nullable=False), Column("description", Text, nullable=False), Column("category", String(30), nullable=False), Column("sku", String(80), nullable=False), Column("unit", String(20), nullable=False), Column("price_minor", Integer, nullable=False), Column("stock", Integer, nullable=False), Column("held", Integer, nullable=False), Column("revision", Integer, nullable=False), Column("published", Boolean, nullable=False), Column("image_ref", String(100)), CheckConstraint("stock >= held AND held >= 0 AND price_minor > 0"))
reservations = Table("ama_h01_reservation", metadata, Column("reservation_id", String(120), primary_key=True), Column("actor", String(120), nullable=False), Column("state", String(20), nullable=False), Column("lines", Text, nullable=False), Column("expires_at", String(50), nullable=False))
ops = Table("ama_h01_op", metadata, Column("key", String(64), primary_key=True), Column("digest", String(64), nullable=False), Column("response", Text, nullable=False))
reversals = Table("ama_h01_reversal", metadata,
    Column("order_id", String(120), primary_key=True), Column("group_id", String(120), primary_key=True),
    Column("reservation_id", String(120), ForeignKey(reservations.c.reservation_id), nullable=False, index=True),
    Column("actor", String(120), nullable=False), Column("lines", Text, nullable=False))
history = Table("ama_h01_history", metadata, Column("id", String(120), primary_key=True), Column("offer_id", String(120), nullable=False), Column("event", Text, nullable=False))
IMAGE = "/api/ama/v1/seller/fixture-image.png"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAGAAAABICAIAAACGBWc0AAABeElEQVR42u3cPQ4BYRDGcSvuoHIFjXvotFoXELVaXECr1bmHxhVUerUoXtls7Nrsx3yR/1RbCJNf5nmzg2x2uz8G1PcaQgAQQAABBBBA/1qjUN1sF7P3xekCUIXLfrdKF+swUpnjnXTZpVzrzcGXyQco0SSX4XhS88rn/ZYzuUiZAlWOTBOgj4GylLIAqo9SKyB7KUWgJkdMZyAzKXmghi5SQNrHuSRQ8ehtcasqBKQ0UAJAbUdGFUhcqhdQt5GxAZKKnsCddOqgJ5NG5UPkvGos59NoTKmZ1NjxfA2xixWZvKTyT0/NRFxW886MB6o4Mr+xzZvlTo/G4usOvdxppMkBSCN32iPjACSVO2MaB6BuuTNLUxSg5rlzGZkoQPW5i0ATBagydxFo3qtiqO0pjktQoIAFEEAAAQQQQAABBBAFEEAAAQQQQAABRAEEEEAAAfQbJfDDYc//uJm9JxOkUhkPFmCCAAIIIIAAAgggCiCAAAIIIID+q160/MKJUAD/dQAAAABJRU5ErkJggg==")
PUBLIC = ("offer_id","merchant_id","name","description","category","unit","price_minor","revision","published","image_ref")

def fail(code, detail): raise HTTPException(code, detail)
def row(uow, table, **where):
    return uow.execute(select(table).filter_by(**where)).mappings().first()
def canon(value): return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False)
def digest(value): return hashlib.sha256(canon(value).encode()).hexdigest()
def actor(p):
    if not p.get("is_authenticated") or not p.get("user_id"): fail(401,"session required")
    return p["user_id"]
def seller(p, merchant):
    a=actor(p)
    if "SELLER" not in p.get("roles",[]) or merchant not in p.get("merchant_ids",[]): fail(403,"merchant denied")
    return a
def owned(uow,p,merchant):
    a=seller(p,merchant)
    s=row(uow,stores,merchant_id=merchant)
    if not s or s["owner_id"]!=a: fail(403,"store denied")
    return s
def lock(uow):
    # A single namespace lock, deliberately conservative; no port commits.
    if uow.execute(update(gate).where(gate.c.id==1).values(n=gate.c.n+1)).rowcount!=1: fail(503,"H01 schema not initialized")
def replay(uow,p,action,key,payload,work):
    a=actor(p)
    if not isinstance(key,str) or not 1<=len(key)<=120: fail(422,"operation key required")
    lock(uow)
    k=digest([a,action,key]); d=digest(payload)
    old=row(uow,ops,key=k)
    if old:
        if old["digest"]!=d: fail(409,"idempotency mismatch")
        return json.loads(old["response"])
    result=work()
    uow.execute(insert(ops).values(key=k,digest=d,response=canon(result)))
    return result
def public(r):
    return dict({k:r[k] for k in PUBLIC},stock_available=r["stock"]-r["held"])
def private(r): return dict(public(r),sku=r["sku"],stock=r["stock"],held=r["held"])
def event(uow,r,kind):
    uow.execute(insert(history).values(id=uuid4().hex,offer_id=r["offer_id"],event=canon({"kind":kind,"revision":r["revision"],"price_minor":r["price_minor"],"stock":r["stock"],"held":r["held"],"published":r["published"]})))
def strict_qty(v):
    if type(v) is not int or not 1<=v<=1000: fail(422,"invalid quantity")
    return v
def parse_time(v):
    try:
        d=datetime.fromisoformat(v.replace("Z","+00:00"))
        if d.tzinfo is None: raise ValueError()
        return d.astimezone(timezone.utc)
    except (AttributeError,ValueError,TypeError): fail(422,"invalid UTC timestamp")
def now(): return datetime.now(timezone.utc)
def initialize(engine):
    metadata.create_all(engine)
    with engine.begin() as u:
        if not row(u,gate,id=1): u.execute(insert(gate).values(id=1,n=0))
def catalog_ports(clock=now, *, reverse_authorize=None):
    def get(p,x,u):
        r=row(u,offers,offer_id=x["offer_id"])
        if not r or not r["published"]: fail(404,"offer unavailable")
        return public(r)
    def listing(p,x,u):
        limit=x.get("limit",30)
        if type(limit) is not int or not 1<=limit<=100: fail(422,"invalid limit")
        q=str(x.get("query") or "").casefold()
        category=x.get("category"); cursor=x.get("cursor") or ""
        rs=u.execute(select(offers).where(offers.c.published.is_(True),offers.c.offer_id>cursor).order_by(offers.c.offer_id)).mappings()
        result=[public(r) for r in rs if (not category or r["category"]==category) and q in (r["name"]+" "+r["description"]).casefold()][:limit+1]
        return {"items":result[:limit],"next_cursor":result[limit-1]["offer_id"] if len(result)>limit else None}
    def settle(u,r,state):
        for line in json.loads(r["lines"]):
            o=row(u,offers,offer_id=line["offer_id"]); qty=line["qty"]
            if not o or o["held"]<qty: fail(409,"reservation integrity")
            values={"held":o["held"]-qty,"revision":o["revision"]+1}
            if state=="CONSUMED": values["stock"]=o["stock"]-qty
            u.execute(update(offers).where(offers.c.offer_id==o["offer_id"]).values(**values))
            event(u,row(u,offers,offer_id=o["offer_id"]),state)
        u.execute(update(reservations).where(reservations.c.reservation_id==r["reservation_id"]).values(state=state))
    def expire(u):
        for r in u.execute(select(reservations).where(reservations.c.state=="HELD")).mappings().all():
            if parse_time(r["expires_at"])<=clock(): settle(u,r,"EXPIRED")
    def reserve(p,x,u):
        def work():
            expire(u)
            expiry=parse_time(x.get("expires_at"))
            if expiry<=clock(): fail(422,"expiry must be future")
            lines=x.get("lines")
            if not isinstance(lines,list) or not 1<=len(lines)<=100: fail(422,"invalid lines")
            seen=set(); validated=[]
            for l in lines:
                if not isinstance(l,dict) or not isinstance(l.get("offer_id"),str): fail(422,"invalid line")
                oid=l["offer_id"]; qty=strict_qty(l.get("qty")); rev=l.get("expected_revision")
                if oid in seen or type(rev) is not int or rev<1: fail(422,"invalid duplicate or revision")
                seen.add(oid); r=row(u,offers,offer_id=oid)
                if not r or not r["published"]: fail(404,"offer unavailable")
                if r["revision"]!=rev or r["stock"]-r["held"]<qty: fail(409,"stock or revision conflict")
                validated.append((r,qty))
            rid=uuid4().hex
            for r,qty in validated:
                u.execute(update(offers).where(offers.c.offer_id==r["offer_id"]).values(held=r["held"]+qty,revision=r["revision"]+1))
                event(u,row(u,offers,offer_id=r["offer_id"]),"HELD")
            u.execute(insert(reservations).values(reservation_id=rid,actor=actor(p),state="HELD",lines=canon(lines),expires_at=expiry.isoformat()))
            return {"reservation_id":rid,"state":"HELD","lines":lines,"expires_at":expiry.isoformat()}
        return replay(u,p,"catalog.reserve",x.get("operation_id"),x,work)
    def transition(p,x,u,target):
        def work():
            r=row(u,reservations,reservation_id=x.get("reservation_id"))
            if not r or r["actor"]!=actor(p): fail(404,"reservation unavailable")
            state=r["state"]
            if state=="HELD":
                state="EXPIRED" if parse_time(r["expires_at"])<=clock() else target
                settle(u,r,state)
            if target=="CONSUMED" and state!="CONSUMED": fail(409,"reservation not consumable")
            if target=="RELEASED" and state not in ("RELEASED","EXPIRED"): fail(409,"reservation not releasable")
            return {"state":state}
        return replay(u,p,"catalog."+("commit" if target=="CONSUMED" else "release"),x.get("operation_id"),x,work)
    def reverse(p,x,u):
        # V2 trusted internal port; no HTTP endpoint. The caller owns the transaction.
        a=actor(p)
        if u is None or reverse_authorize is None: fail(503,"reversal authorization unavailable")
        if not isinstance(x,dict) or set(x)!={"order_id","group_id","reservation_id","lines","operation_id"}: fail(422,"invalid reversal")
        for k in ("order_id","group_id","reservation_id","operation_id"):
            if not isinstance(x[k],str) or not 1<=len(x[k])<=120 or not x[k].strip(): fail(422,"invalid reversal identifier")
        if not isinstance(x["lines"],list) or not 1<=len(x["lines"])<=100: fail(422,"invalid reversal lines")
        seen=set(); lines=[]
        for l in x["lines"]:
            if not isinstance(l,dict) or set(l)!={"offer_id","qty"}: fail(422,"invalid reversal line")
            oid=l["offer_id"]
            if not isinstance(oid,str) or not 1<=len(oid)<=120 or not oid.strip() or oid in seen: fail(422,"invalid reversal offer")
            seen.add(oid); lines.append({"offer_id":oid,"qty":strict_qty(l["qty"])})
        lines.sort(key=lambda l:l["offer_id"])
        x={**x,"lines":lines}
        request=deepcopy(x)
        # H00/H02 must authorize exact immutable group allocation, ownership and eligibility.
        # Receipt-only historical replay is allowed by the trusted adapter, not by caller flags.
        expected={"authorized":True,"actor":a,"order_id":x["order_id"],"group_id":x["group_id"],"reservation_id":x["reservation_id"],"lines":lines}
        # Do not let a mutable adapter argument alias our allocation or idempotency payload.
        adapter_principal=deepcopy(p); adapter_request=deepcopy(request)
        principal_bytes=canon(adapter_principal); request_bytes=canon(adapter_request)
        auth=reverse_authorize(adapter_principal,adapter_request,u)
        try:
            matched=(isinstance(auth,dict) and auth.get("authorized") is True
                     and canon(auth)==canon(expected) and canon(adapter_request)==request_bytes
                     and canon(adapter_principal)==principal_bytes)
        except (TypeError,ValueError):
            matched=False
        if not matched: fail(403,"reversal not authorized")
        def work():
            r=row(u,reservations,reservation_id=x["reservation_id"])
            if not r or r["actor"]!=a: fail(404,"reservation unavailable")
            if r["state"]!="CONSUMED": fail(409,"reservation not consumed")
            result={"state":"REVERSED","order_id":x["order_id"],"group_id":x["group_id"],"reservation_id":x["reservation_id"],"lines":lines}
            prior=row(u,reversals,order_id=x["order_id"],group_id=x["group_id"])
            if prior:
                if prior["reservation_id"]!=r["reservation_id"] or prior["actor"]!=a or json.loads(prior["lines"])!=lines: fail(409,"reversal provenance conflict")
                return result
            consumed={l["offer_id"]:l["qty"] for l in json.loads(r["lines"])}
            used={}
            for prev in u.execute(select(reversals).where(reversals.c.reservation_id==r["reservation_id"])).mappings():
                if prev["order_id"]!=x["order_id"] or prev["actor"]!=a: fail(409,"reservation provenance conflict")
                for l in json.loads(prev["lines"]): used[l["offer_id"]]=used.get(l["offer_id"],0)+l["qty"]
            validated=[]
            for l in lines:
                oid,qty=l["offer_id"],l["qty"]
                o=row(u,offers,offer_id=oid)
                if not o or qty+used.get(oid,0)>consumed.get(oid,0): fail(409,"reversal exceeds consumption")
                if o["stock"]+qty>2147483647: fail(409,"stock overflow")
                validated.append((oid,qty,o))
            for oid,qty,o in validated:
                u.execute(update(offers).where(offers.c.offer_id==oid).values(stock=o["stock"]+qty,revision=o["revision"]+1))
                event(u,row(u,offers,offer_id=oid),"REVERSED")
            u.execute(insert(reversals).values(order_id=x["order_id"],group_id=x["group_id"],reservation_id=r["reservation_id"],actor=a,lines=canon(lines)))
            return result
        return replay(u,p,"catalog.reverse_consumption",x["operation_id"],request,work)
    return {"catalog.get_offer":get,"catalog.list_offers":listing,"catalog.reserve":reserve,"catalog.release":lambda p,x,u:transition(p,x,u,"RELEASED"),"catalog.commit":lambda p,x,u:transition(p,x,u,"CONSUMED"),"catalog.reverse_consumption":reverse}

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
class StoreInput(Strict):
    merchant_id: str=Field(min_length=1,max_length=120)
    name: str=Field(min_length=1,max_length=80)
    description: str=Field(max_length=500)
    expected_revision: StrictInt|None=None
class OfferInput(Strict):
    name: str=Field(min_length=1,max_length=80)
    description: str=Field(max_length=500)
    sku: str=Field(min_length=1,max_length=80)
    category: Literal["Otros","Papelería","Hogar","Tecnología","Ropa","Juguetes"]
    unit: Literal["pieza","paquete","caja"]
    price_minor: StrictInt=Field(gt=0,le=100000000)
    stock: StrictInt=Field(ge=0,le=1000)
    published: bool
    image_ref: Literal["fixture-raster"]|None=None
class EditInput(OfferInput):
    expected_revision: StrictInt=Field(ge=1)
def safe_text(*values):
    # Conservative subset of R020 contact guard; no claim of exhaustive PII detection.
    for v in values:
        s=unicodedata.normalize("NFKC",v)
        if not s.strip() and v: fail(422,"invalid text")
        if "@" in s or re.search(r"(?i)\b[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b",s) or re.search(r"(?:\d[\s./\-\u2013\u2014()]*){10,}",s): fail(422,"public text contains possible contact data")
def build_router(*,ports,principal_dependency):
    router=APIRouter(prefix="/api/ama/v1/seller")
    def uow():
        factory=ports.get("h01.uow")
        if not factory: fail(503,"H01 transaction unavailable")
        return factory()
    cp=catalog_ports(ports.get("h01.clock",now))
    @router.get("/ui",include_in_schema=False)
    def ui(): return FileResponse(Path(__file__).parent/"static/ama/h01/index.html")
    @router.get("/fixture-image.png")
    def image(): return Response(PNG,media_type="image/png")
    @router.get("/catalog")
    def listing(query:str="",category:str|None=None,cursor:str|None=None,limit:int=30,p=Depends(principal_dependency)):
        with uow() as u: return cp["catalog.list_offers"](p,dict(query=query,category=category,cursor=cursor,limit=limit),u)
    @router.get("/catalog/{oid}")
    def get(oid:str,p=Depends(principal_dependency)):
        with uow() as u: return cp["catalog.get_offer"](p,{"offer_id":oid},u)
    @router.get("/stores/{merchant}")
    def store_public(merchant:str):
        with uow() as u:
            s=row(u,stores,merchant_id=merchant)
            if not s: fail(404,"store unavailable")
            return {k:s[k] for k in ("merchant_id","name","description","revision")}
    @router.put("/store")
    def store_put(x:StoreInput,p=Depends(principal_dependency),key:str=Header(alias="Idempotency-Key")):
        seller(p,x.merchant_id); safe_text(x.name,x.description)
        if not x.name.strip(): fail(422,"name required")
        with uow() as u:
            def work():
                s=row(u,stores,merchant_id=x.merchant_id)
                if s and s["owner_id"]!=actor(p): fail(403,"store denied")
                if (s and x.expected_revision!=s["revision"]) or (not s and x.expected_revision is not None): fail(409,"stale store")
                v=dict(name=x.name.strip(),description=x.description.strip(),revision=s["revision"]+1 if s else 1)
                if s: u.execute(update(stores).where(stores.c.merchant_id==x.merchant_id).values(**v))
                else: u.execute(insert(stores).values(merchant_id=x.merchant_id,owner_id=actor(p),**v))
                return dict(merchant_id=x.merchant_id,**v)
            return replay(u,p,"store.put",key,x.model_dump(),work)
    @router.get("/mine/{merchant}")
    def mine(merchant:str,p=Depends(principal_dependency)):
        with uow() as u:
            s=owned(u,p,merchant)
            return {"store":{k:s[k] for k in ("merchant_id","name","description","revision")},"items":[private(r) for r in u.execute(select(offers).where(offers.c.merchant_id==merchant)).mappings()]}
    @router.post("/stores/{merchant}/offers",status_code=201)
    def create(merchant:str,x:OfferInput,p=Depends(principal_dependency),key:str=Header(alias="Idempotency-Key")):
        safe_text(x.name,x.description,x.sku)
        if not x.name.strip() or not x.sku.strip(): fail(422,"name and SKU required")
        if x.stock<1: fail(422,"initial stock must be positive")
        with uow() as u:
            owned(u,p,merchant)
            def work():
                owned(u,p,merchant)
                if row(u,offers,merchant_id=merchant,sku=x.sku): fail(409,"duplicate SKU")
                oid=uuid4().hex
                v=x.model_dump(); v["image_ref"]=IMAGE if x.image_ref else None
                u.execute(insert(offers).values(offer_id=oid,merchant_id=merchant,held=0,revision=1,**v))
                r=row(u,offers,offer_id=oid); event(u,r,"CREATED"); return private(r)
            return replay(u,p,"offer.create",key,dict(merchant=merchant,**x.model_dump()),work)
    @router.put("/offers/{oid}")
    def edit(oid:str,x:EditInput,p=Depends(principal_dependency),key:str=Header(alias="Idempotency-Key")):
        safe_text(x.name,x.description,x.sku)
        if not x.name.strip() or not x.sku.strip(): fail(422,"name and SKU required")
        with uow() as u:
            actor(p); before=row(u,offers,offer_id=oid)
            if not before: fail(404,"offer unavailable")
            owned(u,p,before["merchant_id"])
            def work():
                actor(p); r=row(u,offers,offer_id=oid)
                if not r: fail(404,"offer unavailable")
                owned(u,p,r["merchant_id"])
                if x.expected_revision!=r["revision"] or x.stock<r["held"]: fail(409,"stale or reserved stock")
                duplicate=row(u,offers,merchant_id=r["merchant_id"],sku=x.sku)
                if duplicate and duplicate["offer_id"]!=oid: fail(409,"duplicate SKU")
                v=x.model_dump(exclude={"expected_revision"}); v["image_ref"]=IMAGE if x.image_ref else None
                u.execute(update(offers).where(offers.c.offer_id==oid).values(**v,revision=r["revision"]+1))
                r=row(u,offers,offer_id=oid); event(u,r,"EDITED" if x.published else "WITHDRAWN"); return private(r)
            return replay(u,p,"offer.edit",key,dict(offer_id=oid,**x.model_dump()),work)
    @router.get("/offers/{oid}/history")
    def hist(oid:str,p=Depends(principal_dependency)):
        with uow() as u:
            actor(p); r=row(u,offers,offer_id=oid)
            if not r: fail(404,"offer unavailable")
            owned(u,p,r["merchant_id"])
            data=[json.loads(v["event"]) for v in u.execute(select(history).where(history.c.offer_id==oid)).mappings()]
            return sorted(data,key=lambda e:e["revision"])
    @router.get("/orders/{merchant}")
    def orders(merchant:str,p=Depends(principal_dependency)):
        with uow() as u:
            owned(u,p,merchant)
            adapter=ports.get("orders.list")
            if not adapter: fail(503,"orders fixture unavailable")
            data=adapter(p,{"scope":"seller","cursor":None,"limit":100},u)
            items=[]
            for o in data["items"]:
                lines=[{k:l[k] for k in ("offer_id","merchant_id","qty","price_minor")} for l in o.get("lines",[]) if l.get("merchant_id")==merchant]
                if lines: items.append({"order_id":o["order_id"],"state":o["state"],"lines":lines})
            return {"items":items,"mode":"SIMULATED_ONLY"}
    @router.get("/cash/{merchant}")
    def cash(merchant:str,p=Depends(principal_dependency)):
        data=orders(merchant,p)
        return {"mode":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED","orders":len(data["items"]),"draft_value_minor":sum(l["qty"]*l["price_minor"] for o in data["items"] if o["state"]=="DRAFT" for l in o["lines"])}
    return router
