"""AMA H02 isolated buyer module. No production or payment adapter is installed here."""
import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Table, Column, String, Integer, JSON, MetaData, select, insert, update
from sqlalchemy.exc import IntegrityError

metadata = MetaData()
resources = Table("ama_h02_resource", metadata,
    Column("id", String(64), primary_key=True), Column("kind", String(24), nullable=False),
    Column("owner", String(128), nullable=False, index=True),
    Column("revision", Integer, nullable=False), Column("data", JSON, nullable=False))
receipts = Table("ama_h02_idempotency", metadata,
    Column("actor", String(128), primary_key=True), Column("action", String(160), primary_key=True),
    Column("key", String(128), primary_key=True), Column("digest", String(64), nullable=False),
    Column("response", JSON, nullable=False))
origins = Table("ama_h02_order_origin", metadata,
    Column("origin_type", String(16), primary_key=True),
    Column("origin_id", String(64), primary_key=True),
    Column("order_id", String(64), nullable=False, unique=True))

def fail(code, message):
    raise HTTPException(code, message)

def strict_int(n, lo=1, hi=1000000):
    if type(n) is not int or not lo <= n <= hi:
        fail(422, "invalid integer")
    return n

def string(v, limit=200, empty=False):
    if not isinstance(v, str) or len(v) > limit or (not empty and not v.strip()):
        fail(422, "invalid string")
    return v

def actor(p, buyer=True):
    if not p or not p.get("is_authenticated") or not p.get("user_id"):
        fail(401, "session required")
    if buyer and "BUYER" not in p.get("roles", []):
        fail(403, "buyer required")
    return p["user_id"]

def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()

def utcnow():
    return datetime.now(timezone.utc)

def iso(t):
    return t.isoformat()

def read(s, ident, kind, owner=None, lock=False):
    q = select(resources).where(resources.c.id == ident, resources.c.kind == kind)
    if owner is not None:
        q = q.where(resources.c.owner == owner)
    if lock:
        q = q.with_for_update()
    r = s.execute(q).mappings().first()
    if r is None:
        fail(404, "resource unavailable")
    return dict(r)

def dto(r):
    return {"id": r["id"], "revision": r["revision"], **r["data"]}

def create(s, kind, owner, data):
    r = dict(id=uuid4().hex, kind=kind, owner=owner, revision=1, data=data)
    s.execute(insert(resources).values(**r))
    return r

def save(s, r, data):
    rev = r["revision"]
    result = s.execute(update(resources).where(resources.c.id == r["id"], resources.c.revision == rev)
                       .values(revision=rev+1, data=data))
    if result.rowcount != 1:
        fail(409, "stale revision")
    return {**r, "revision": rev+1, "data": data}

def expect(r, body):
    if strict_int(body.get("expected_revision"), 1, 2147483647) != r["revision"]:
        fail(409, "stale revision")

def once(s, p, action, key, body, fn):
    who = actor(p, buyer=False)
    key = string(key, 128)
    h = digest(body)
    q = select(receipts).where(receipts.c.actor == who, receipts.c.action == action, receipts.c.key == key)
    previous = s.execute(q).mappings().first()
    if previous:
        if previous["digest"] != h:
            fail(409, "idempotency mismatch")
        return previous["response"]
    # Insert before side effects; unique constraint serializes conflicting keys.
    claim = insert(receipts).values(actor=who, action=action, key=key, digest=h, response={})
    if s.get_bind().dialect.name == "postgresql":
        try:
            with s.begin_nested():
                s.execute(claim)
        except IntegrityError:
            # READ COMMITTED sees the winner after its unique-key lock is released.
            previous = s.execute(q).mappings().first()
            if previous and previous["digest"] == h:
                return previous["response"]
            fail(409, "idempotency conflict")
    else:
        # SQLite legacy transaction mode can commit a first SAVEPOINT on release.
        # Start with outer-transaction DML; do not claim concurrent replay parity.
        s.execute(claim)
    result = fn()
    s.execute(update(receipts).where(receipts.c.actor == who, receipts.c.action == action,
                                    receipts.c.key == key).values(response=result))
    return result

class Buyer:
    def __init__(self, ports):
        self.ports = ports
        self.clock = ports.get("h02.clock", utcnow)

    def call(self, name, p, payload, s):
        f = self.ports.get(name)
        if not callable(f):
            fail(503, "port unavailable: " + name)
        result = f(p, payload, s)
        if not isinstance(result, dict):
            fail(503, "invalid port response")
        return result

    def obligations(self, p, cart, s):
        d = self.call("wishes.obligations", p, {"cart_id": cart}, s)
        if any(type(d.get(k)) is not int or d[k] != 0 for k in ("pending_minor", "confirmed_minor", "unapplied_minor")) or d.get("has_open_case") is not False:
            fail(409, "obligations or unresolved reconciliation")

    def offer(self, p, ident, s):
        d = self.call("catalog.get_offer", p, {"offer_id": string(ident, 128)}, s)
        if d.get("offer_id") != ident or d.get("published") is not True:
            fail(404, "offer unavailable")
        return {k: d[k] for k in ("offer_id","merchant_id","name","description","category","unit","price_minor","stock_available","revision","published","image_ref")}

    def snapshots(self, p, lines, s, reprice=False):
        if not isinstance(lines, list) or len(lines) > 100:
            fail(422, "invalid line list")
        result, seen = [], set()
        for line in lines:
            if not isinstance(line, dict):
                fail(422, "invalid line")
            o = self.offer(p, line.get("offer_id"), s)
            if o["offer_id"] in seen:
                fail(422, "duplicate offer")
            seen.add(o["offer_id"])
            qty = strict_int(line.get("qty"))
            if qty > strict_int(o["stock_available"],0):
                fail(409,"insufficient stock")
            if not reprice and strict_int(line.get("expected_revision"),1,2147483647) != o["revision"]:
                fail(409,"stale offer")
            result.append({"offer_id":o["offer_id"],"merchant_id":o["merchant_id"],"name":o["name"],
                "unit":o["unit"],"category":o["category"],"qty":qty,
                "expected_revision":strict_int(o["revision"],1,2147483647),
                "price_minor":strict_int(o["price_minor"],1,1000000000),
                "note":string(line.get("note",""),500,True)})
        return result

    def timestamp(self):
        value=self.clock()
        if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None:
            fail(503,"UTC clock unavailable")
        return value.astimezone(timezone.utc).isoformat()

    def new_cart(self, p, b, s):
        who=actor(p)
        if len(s.execute(select(resources.c.id).where(resources.c.kind=="cart",resources.c.owner==who)).all()) >= 100:
            fail(409,"cart limit")
        d={"name":string(b.get("name"),120),"notes":"","budget_minor":0,
           "visibility":"PRIVATE","state":"OPEN","lines":[],"history":[]}
        return dto(create(s,"cart",who,{**d,"updated_at":self.timestamp()}))

    def edit_cart(self,p,ident,b,s):
        who=actor(p)
        op=b.get("op")
        if op in ("move","copy","merge"):
            target_id=string(b.get("target_id"),64)
            if target_id==ident: fail(409,"same cart")
            # Acquire both owner-filtered locks in stable order before editing either cart.
            locked=s.execute(select(resources.c.id).where(resources.c.kind=="cart",resources.c.owner==who,
                resources.c.id.in_([ident,target_id])).order_by(resources.c.id).with_for_update()).all()
            if len(locked)!=2: fail(404,"resource unavailable")
        r=read(s,ident,"cart",who,True); expect(r,b)
        d=dict(r["data"])
        if d["state"]=="DELETED" or (d["state"]!="OPEN" and op!="reopen"):
            fail(409,"cart not editable")
        self.obligations(p,ident,s)
        if op in ("clear","archive","delete","restore","replace","merge","move","copy","duplicate") and b.get("confirm") is not True:
            fail(422,"explicit confirmation required")
        stamp=self.timestamp()
        old={k:v for k,v in d.items() if k!="history"}
        lines=[dict(l) for l in d["lines"]]
        if op=="info":
            d.update(name=string(b.get("name",d["name"]),120),notes=string(b.get("notes",d["notes"]),1000,True),
                     budget_minor=strict_int(b.get("budget_minor",d["budget_minor"]),0,1000000000))
        elif op in ("add","qty","remove","replace","line_note"):
            offer_id=string(b.get("offer_id"),128)
            existing=next((l for l in lines if l["offer_id"]==offer_id),None)
            if op=="add":
                if "explicit_destination" in b:
                    if b["explicit_destination"] is not True or b.get("confirm") is not True:
                        fail(422,"explicit destination confirmation required")
                    if d["visibility"]!="PRIVATE": fail(409,"private destination required")
                qty=strict_int(b.get("qty"))
                if existing:
                    if existing["expected_revision"]!=b.get("offer_revision"):
                        fail(409,"stale line")
                    existing["qty"]+=qty
                else:
                    lines.append({"offer_id":offer_id,"qty":qty,"expected_revision":b.get("offer_revision")})
            elif existing is None:
                fail(404,"line unavailable")
            elif op=="qty":
                existing["qty"]=strict_int(b.get("qty"))
            elif op=="remove":
                lines.remove(existing)
            elif op=="line_note":
                existing["note"]=string(b.get("note"),500,True)
            else:
                lines.remove(existing)
                lines.append({"offer_id":string(b.get("replacement_id"),128),"qty":existing["qty"],
                              "expected_revision":b.get("offer_revision"),"note":existing["note"]})
        elif op=="save":
            lines=b.get("lines")
        elif op=="sort":
            field=b.get("field")
            if field not in ("name","merchant_id","category"):
                fail(422,"invalid sort")
            lines.sort(key=lambda l:l[field])
        elif op=="reprice":
            pass
        elif op=="clear":
            ids=b.get("offer_ids")
            if ids is None: lines=[]
            elif isinstance(ids,list) and all(isinstance(i,str) for i in ids):
                lines=[l for l in lines if l["offer_id"] not in ids]
            else: fail(422,"invalid selection")
        elif op=="restore":
            idx=strict_int(b.get("history_index"),0,len(d["history"])-1)
            old_version=d["history"][idx]
            lines=old_version["lines"]
        elif op in ("archive","delete","reopen"):
            if op=="delete":
                if s.execute(select(origins.c.order_id).where(origins.c.origin_type=="CART",origins.c.origin_id==ident)).first():
                    fail(409,"order history exists")
            d["state"]={"archive":"ARCHIVED","delete":"DELETED","reopen":"OPEN"}[op]
        elif op=="duplicate":
            copied={**d,"name":string(b.get("name",d["name"]+" copia"),120),"history":[],"lines":self.snapshots(p,lines,s)}
            return dto(create(s,"cart",r["owner"],{**copied,"updated_at":stamp}))
        elif op in ("move","copy","merge"):
            target_id=string(b.get("target_id"),64)
            if target_id==ident: fail(409,"same cart")
            target=read(s,target_id,"cart",r["owner"],True)
            if strict_int(b.get("target_revision"),1,2147483647)!=target["revision"] or target["data"]["state"]!="OPEN":
                fail(409,"target stale or closed")
            self.obligations(p,target_id,s)
            selected=b.get("offer_ids",[l["offer_id"] for l in lines])
            if not isinstance(selected,list) or not selected or any(i not in {l["offer_id"] for l in lines} for i in selected):
                fail(422,"invalid selection")
            if op=="merge" and set(selected)!={l["offer_id"] for l in lines}:
                fail(422,"merge requires all lines")
            t=dict(target["data"])
            combined={l["offer_id"]:dict(l) for l in t["lines"]}
            for l in lines:
                if l["offer_id"] not in selected: continue
                e=combined.get(l["offer_id"])
                if e:
                    if e["expected_revision"]!=l["expected_revision"] or e["note"]!=l["note"]:
                        fail(409,"incompatible line")
                    e["qty"]+=l["qty"]
                else: combined[l["offer_id"]]=dict(l)
            t["history"]=(t["history"]+[{k:v for k,v in t.items() if k!="history"}])[-30:]
            t["lines"]=self.snapshots(p,list(combined.values()),s)
            updated=save(s,target,{**t,"updated_at":stamp})
            if op=="copy": return {"source":dto(r),"target":dto(updated)}
            lines=[l for l in lines if l["offer_id"] not in selected]
            if op=="merge": d["state"]="ARCHIVED"
            d["lines"]=self.snapshots(p,lines,s)
            d["history"]=(d["history"]+[old])[-30:]
            return {"source":dto(save(s,r,{**d,"updated_at":stamp})),"target":dto(updated)}
        else: fail(422,"unknown cart operation")
        d["lines"]=lines if op in ("archive","delete") else self.snapshots(p,lines,s,reprice=op=="reprice")
        d["history"]=(d["history"]+[old])[-30:]
        return dto(save(s,r,{**d,"updated_at":stamp}))

    def quote(self,p,b,s):
        r=read(s,string(b.get("cart_id"),64),"cart",actor(p),True); expect(r,b)
        if r["data"]["state"]!="OPEN": fail(409,"cart closed")
        self.obligations(p,r["id"],s)
        lines=self.snapshots(p,r["data"]["lines"],s)
        if not lines: fail(422,"empty cart")
        mode=b.get("delivery_mode")
        destination=b.get("synthetic_destination_id")
        if mode not in ("PICKUP","DELIVERY") or destination not in ("test-destination-a","test-destination-b"):
            fail(422,"choose synthetic delivery")
        quote=self.call("logistics.quote",p,{"lines":lines,"delivery_mode":mode,"synthetic_destination_id":destination},s)
        if quote.get("mode")!="SIMULATED": fail(503,"simulation required")
        expiry=datetime.fromisoformat(quote["expires_at"].replace("Z","+00:00"))
        if expiry<=self.clock(): fail(409,"expired quote")
        cost=strict_int(quote["cost_minor"],0,1000000000)
        data={"cart_id":r["id"],"cart_revision":r["revision"],"lines":lines,
              "delivery_mode":mode,"synthetic_destination_id":destination,"quote":quote,
              "total_minor":sum(l["qty"]*l["price_minor"] for l in lines)+cost,"state":"REVIEW"}
        return dto(create(s,"quote",r["owner"],data))

    def rfq_snapshot(self,p,b,s,who,ident):
        if self.ports.get("h02.sandbox_enabled") is not True: fail(503,"sandbox gate closed")
        if not callable(self.ports.get("h02.authorize_rfq_award")): fail(503,"v2 RFQ award adapter unavailable")
        raw=b.get("lines")
        if not isinstance(raw,list) or not 1<=len(raw)<=100: fail(422,"invalid RFQ lines")
        normal=[]
        for l in raw:
            if not isinstance(l,dict) or set(l)!={"offer_id","qty","expected_revision","unit_price_minor","line_total_minor"}:
                fail(422,"invalid RFQ line shape")
            qty=strict_int(l["qty"])
            price=strict_int(l["unit_price_minor"],1,1000000000)
            amount=strict_int(l["line_total_minor"],1,1000000000000000)
            if amount!=qty*price: fail(422,"RFQ line total mismatch")
            normal.append({"offer_id":string(l["offer_id"],128),"qty":qty,
                           "expected_revision":strict_int(l["expected_revision"],1,2147483647),
                           "unit_price_minor":price,"line_total_minor":amount})
        if len({l["offer_id"] for l in normal})!=len(normal): fail(422,"duplicate RFQ offer")
        normal.sort(key=lambda l:l["offer_id"])
        if raw!=normal: fail(422,"RFQ lines must be canonical")
        if b.get("currency")!="MXN": fail(422,"invalid RFQ currency")
        total=strict_int(b.get("quote_total_minor"),1,100000000000000000)
        if total!=sum(l["line_total_minor"] for l in normal): fail(422,"RFQ total mismatch")
        snap={"award_id":string(b.get("award_id"),128),"award_revision":strict_int(b.get("award_revision"),1,2147483647),
              "quote_id":string(b.get("quote_id"),128),"quote_revision":strict_int(b.get("quote_revision"),1,2147483647),
              "currency":"MXN","quote_total_minor":total,"lines":normal}
        expected_digest=digest(snap)
        auth=self.call("h02.authorize_rfq_award",p,deepcopy({"origin_id":ident,"price_snapshot":snap}),s)
        if auth.get("authorized") is not True or auth.get("owner_id")!=who or auth.get("origin_id")!=ident:
            fail(403,"RFQ award not authorized")
        if not isinstance(auth.get("price_snapshot"),dict) or digest(auth["price_snapshot"])!=expected_digest:
            fail(409,"RFQ award snapshot mismatch")
        try:
            expiry=datetime.fromisoformat(auth["expires_at"].replace("Z","+00:00"))
            now=datetime.fromisoformat(self.timestamp())
            if expiry.tzinfo is None: raise ValueError("naive expiry")
        except (KeyError,AttributeError,TypeError,ValueError):
            fail(503,"RFQ award expiry unavailable")
        if expiry<=now: fail(409,"RFQ award expired")
        # Catalog validates identity and availability, not the accepted award price.
        lines=self.snapshots(p,[{k:l[k] for k in ("offer_id","qty","expected_revision")} for l in normal],s)
        for line,accepted in zip(lines,normal):
            line["price_minor"]=accepted["unit_price_minor"]
            line["line_total_minor"]=accepted["line_total_minor"]
        return lines,snap

    def create_draft(self,p,b,s):
        who=actor(p); typ=b.get("origin_type"); ident=string(b.get("origin_id"),64)
        if typ not in ("CART","RFQ"): fail(422,"invalid origin")
        extra={}
        if typ=="CART":
            lines=self.snapshots(p,b.get("lines"),s)
            if not lines: fail(422,"empty order")
            cart=read(s,ident,"cart",who,True)
            if cart["data"]["state"]!="OPEN" or cart["data"]["lines"]!=lines: fail(409,"cart changed")
            self.obligations(p,ident,s)
        else:
            lines,snap=self.rfq_snapshot(p,b,s,who,ident)
            extra={"award_id":snap["award_id"],"merchandise_total_minor":snap["quote_total_minor"],
                   "currency":"MXN","price_snapshot":snap}
        if s.execute(select(origins.c.order_id).where(origins.c.origin_type==typ,origins.c.origin_id==ident)).first():
            fail(409,"order origin already used")
        groups=[{"group_id":uuid4().hex,"merchant_id":m,"state":"DRAFT"} for m in sorted({l["merchant_id"] for l in lines})]
        order=create(s,"order",who,{"origin_type":typ,"origin_id":ident,"lines":lines,"groups":groups,"state":"DRAFT",**extra})
        s.execute(insert(origins).values(origin_type=typ,origin_id=ident,order_id=order["id"]))
        return {"order_id":order["id"],"state":"DRAFT","revision":1,**extra}

    def confirm(self,p,b,s):
        who=actor(p)
        if self.ports.get("h02.sandbox_enabled") is not True:
            fail(503,"sandbox gate closed")
        q=read(s,string(b.get("quote_id"),64),"quote",who,True); expect(q,b)
        d=q["data"]
        if d["state"]!="REVIEW" or b.get("accept") is not True:
            fail(409,"review acceptance required")
        if datetime.fromisoformat(d["quote"]["expires_at"].replace("Z","+00:00"))<=self.clock(): fail(409,"quote expired")
        if strict_int(b.get("total_minor"),1,100000000000000)!=d["total_minor"]: fail(409,"total changed")
        cart=read(s,d["cart_id"],"cart",who,True)
        if cart["revision"]!=d["cart_revision"] or cart["data"]["state"]!="OPEN": fail(409,"cart changed")
        self.obligations(p,cart["id"],s)
        lines=self.snapshots(p,d["lines"],s)
        if lines!=d["lines"]: fail(409,"offer changed")
        # Re-quote using the same frozen delivery selection; compare material fields.
        current=self.call("logistics.quote",p,{"lines":lines,"delivery_mode":d["delivery_mode"],
                   "synthetic_destination_id":d["synthetic_destination_id"]},s)
        if current.get("mode")!="SIMULATED" or any(current.get(k)!=d["quote"].get(k) for k in ("groups","cost_minor","revision")):
            fail(409,"delivery changed")
        draft=self.create_draft(p,{"origin_type":"CART","origin_id":cart["id"],"lines":lines},s)
        order=read(s,draft["order_id"],"order",who,True)
        op=order["id"]
        reservation=self.call("catalog.reserve",p,{"lines":[{k:l[k] for k in ("offer_id","qty","expected_revision")} for l in lines],
                    "expires_at":d["quote"]["expires_at"],"operation_id":op+":reserve"},s)
        if reservation.get("state")!="HELD": fail(409,"reservation not held")
        consumed=self.call("catalog.commit",p,{"reservation_id":reservation["reservation_id"],"operation_id":op+":commit"},s)
        if consumed.get("state")!="CONSUMED": fail(409,"reservation not consumed")
        # No payment port invoked; separate explicitly simulated action.
        result=save(s,order,{**order["data"],"state":"CONFIRMED_SIMULATED","groups":[{**g,"state":"CONFIRMED_SIMULATED"} for g in order["data"]["groups"]],
                   "total_minor":d["total_minor"],"quote":d["quote"],"reservation_id":reservation["reservation_id"],"payment":"NOT_ATTEMPTED"})
        save(s,q,{**d,"state":"CONSUMED"})
        save(s,cart,{**cart["data"],"state":"ORDERED","updated_at":self.timestamp()})
        return self.project(p,result)

    def project(self,p,r):
        who=actor(p,False); d=r["data"]
        if r["owner"]==who:
            return {"order_id":r["id"],"revision":r["revision"],**d}
        mids=set(p.get("merchant_ids",[])) if "SELLER" in p.get("roles",[]) else set()
        groups=[g for g in d["groups"] if g["merchant_id"] in mids]
        if not groups: fail(404,"order unavailable")
        lines=[{k:l[k] for k in ("offer_id","merchant_id","name","qty","price_minor","unit")} for l in d["lines"] if l["merchant_id"] in mids]
        return {"order_id":r["id"],"revision":r["revision"],"groups":groups,"lines":lines,"state":d["state"]}

    def get_order(self,p,b,s):
        return self.project(p,read(s,string(b.get("order_id"),64),"order"))

    def list_orders(self,p,b,s):
        who=actor(p,False); scope=b.get("scope")
        if scope not in ("buyer","seller"): fail(422,"invalid scope")
        if scope=="seller" and "SELLER" not in p.get("roles",[]): fail(403,"seller required")
        limit=strict_int(b.get("limit",50),1,100)
        q=select(resources).where(resources.c.kind=="order").order_by(resources.c.id)
        if scope=="buyer": q=q.where(resources.c.owner==who)
        cursor=b.get("cursor")
        if cursor: q=q.where(resources.c.id>string(cursor,64))
        visible=[]
        for r in s.execute(q).mappings():
            if scope=="seller" and not any(g["merchant_id"] in p.get("merchant_ids",[]) for g in r["data"]["groups"]): continue
            visible.append(self.project(p,dict(r)))
            if len(visible)>limit: break
        return {"items":visible[:limit],"next_cursor":visible[limit-1]["order_id"] if len(visible)>limit else None}

    def carts_list(self,p,b,s):
        if s is None: fail(503,"caller-owned uow required")
        who=actor(p)
        if b.get("scope")!="own": fail(422,"invalid cart scope")
        limit=strict_int(b.get("limit",50),1,100)
        cursor=b.get("cursor")
        q=select(resources).where(resources.c.owner==who,resources.c.kind=="cart").order_by(resources.c.id)
        if cursor is not None: q=q.where(resources.c.id>string(cursor,64))
        items=[]
        for r in s.execute(q).mappings():
            d=r["data"]
            if d["state"]=="DELETED": continue
            items.append({"cart_id":r["id"],"name":d["name"],"state":d["state"],"revision":r["revision"],
                          "line_count":len(d["lines"]),"updated_at":d.get("updated_at")})
            if len(items)>limit: break
        return {"items":items[:limit],"next_cursor":items[limit-1]["cart_id"] if len(items)>limit else None}

    def cart_snapshot(self,p,b,s):
        if s is None: fail(503,"caller-owned uow required")
        who=actor(p)
        r=read(s,string(b.get("cart_id"),64),"cart",who)
        if r["data"]["state"]=="DELETED": fail(404,"cart unavailable")
        if r["data"]["state"]!="OPEN": fail(409,"cart closed")
        return {"cart_id":r["id"],"owner_id":who,"revision":r["revision"],
                "lines":[{k:l[k] for k in ("offer_id","qty","expected_revision")} for l in r["data"]["lines"]]}

    def reversal_allocation(self,r,g):
        d=r["data"]
        return {"order_id":r["id"],"group_id":g["group_id"],"reservation_id":string(d.get("reservation_id"),128),
                "lines":sorted([{k:l[k] for k in ("offer_id","qty")} for l in d["lines"] if l["merchant_id"]==g["merchant_id"]],
                               key=lambda l:l["offer_id"])}

    def reverse_authorization(self,p,b,s):
        if s is None: fail(503,"caller-owned uow required")
        who=actor(p)
        r=read(s,string(b.get("order_id"),64),"order",who,True)
        d=r["data"]
        g=next((g for g in d["groups"] if g["group_id"]==b.get("group_id")),None)
        if not g or d.get("payment")!="NOT_ATTEMPTED":
            fail(403,"reversal not eligible")
        if self.ports.get("h02.sandbox_enabled") is not True: fail(503,"sandbox gate closed")
        if g["state"] not in ("CONFIRMED_SIMULATED","CANCELLED"):
            fail(403,"reversal not eligible")
        allocation=self.reversal_allocation(r,g)
        if not allocation["lines"] or digest({k:b.get(k) for k in allocation})!=digest(allocation):
            fail(403,"reversal allocation mismatch")
        if g["state"]=="CANCELLED":
            # Historical replay authorization only if committed cancellation and exact receipt agree.
            prior=d.get("reversals",{}).get(g["group_id"])
            if not isinstance(prior,dict) or digest(prior)!=digest({"state":"REVERSED",**allocation}):
                fail(403,"no historical reversal evidence")
        return {"authorized":True,"actor":who,**allocation}

    def transition(self,p,b,s):
        who=actor(p,False); r=read(s,string(b.get("order_id"),64),"order",lock=True)
        self.project(p,r); expect(r,b)
        d=dict(r["data"]); groups=[dict(g) for g in d["groups"]]
        g=next((g for g in groups if g["group_id"]==b.get("group_id")),None)
        if g is None: fail(404,"group unavailable")
        state=b.get("next_state")
        if r["owner"]==who:
            if state!="CANCELLED": fail(409,"buyer transition denied")
            if g["state"]!="DRAFT":
                # Deliberately conservative: confirmed, unpaid and not yet processing.
                if g["state"]!="CONFIRMED_SIMULATED" or d.get("payment")!="NOT_ATTEMPTED":
                    fail(409,"group cancellation unavailable")
                if self.ports.get("h02.sandbox_enabled") is not True: fail(503,"sandbox gate closed")
                allocation=self.reversal_allocation(r,g)
                if not allocation["lines"]: fail(409,"empty group allocation")
                req={**allocation,"operation_id":r["id"]+":"+g["group_id"]+":reverse"}
                expected_digest=digest({"state":"REVERSED",**allocation})
                response=self.call("catalog.reverse_consumption",p,deepcopy(req),s)
                if digest(response)!=expected_digest: fail(503,"reversal receipt mismatch")
                d["reversals"]={**d.get("reversals",{}),g["group_id"]:response}
        elif "SELLER" not in p.get("roles",[]) or g["merchant_id"] not in p.get("merchant_ids",[]):
            fail(404,"group unavailable")
        elif (g["state"],state) not in (("CONFIRMED_SIMULATED","PROCESSING_SIMULATED"),("PROCESSING_SIMULATED","READY_SIMULATED"),("READY_SIMULATED","COMPLETED_SIMULATED")):
            fail(409,"transition denied")
        g["state"]=state; d["groups"]=groups
        states={g["state"] for g in groups}
        d["state"]=next(iter(states)) if len(states)==1 else "MIXED_SIMULATED"
        return self.project(p,save(s,r,d))

    def pay(self,p,b,s):
        r=read(s,string(b.get("order_id"),64),"order",actor(p),True); expect(r,b)
        d=r["data"]
        if d["state"]!="CONFIRMED_SIMULATED" or d["payment"]!="NOT_ATTEMPTED" or b.get("accept_simulation") is not True:
            fail(409,"simulation not accepted")
        # Dedicated test-only adapter, explicitly denied when gate is absent.
        if self.ports.get("h02.simulation_enabled") is not True:
            fail(503,"simulation gate closed")
        x=self.call("payment.simulate",p,{"subject_type":"ORDER","subject_id":r["id"],"amount_minor":d["total_minor"],"operation_id":r["id"]+":simulate"},s)
        if x.get("state")!="SIMULATED_ONLY" or x.get("bank_settlement")!="NOT_VERIFIED":
            fail(503,"invalid simulation response")
        return self.project(p,save(s,r,{**d,"payment":"SIMULATED_ONLY","simulation":x}))

    def order_ports(self):
        def read_port(fn):
            def wrapped(p,b,s):
                if s is None: fail(503,"caller-owned uow required")
                return fn(p,b,s)
            return wrapped
        def mutation(name, fn):
            return read_port(lambda p,b,s: once(s,p,name,b.get("operation_id"),b,lambda:fn(p,b,s)))
        return {"orders.create_draft":mutation("orders.create_draft",self.create_draft),
                "orders.get":read_port(self.get_order),"orders.list":read_port(self.list_orders),
                "orders.transition":mutation("orders.transition",self.transition),
                "carts.list":read_port(self.carts_list),"cart_snapshot":read_port(self.cart_snapshot),
                "h02.reverse_authorization":read_port(self.reverse_authorization)}

def build_router(*,ports,principal_dependency):
    service=Buyer(ports)
    router=APIRouter(prefix="/api/ama/v1/buyer")
    def run(p,fn):
        factory=ports.get("h02.uow")
        if not callable(factory): fail(503,"uow unavailable")
        try:
            with factory() as s:
                return fn(s)
        except IntegrityError:
            fail(409,"transaction conflict")
    def mutate(request,p,action,body,fn):
        return run(p,lambda s:once(s,p,action,request.headers.get("Idempotency-Key"),body,lambda:fn(s)))
    @router.get("/catalog")
    def catalog(q:str="",category:str="",cursor:str|None=None,limit:int=20,p=Depends(principal_dependency)):
        def project_catalog(s):
            response=service.call("catalog.list_offers",p,{"query":string(q,200,True),"category":string(category,120,True),"cursor":cursor,"limit":strict_int(limit,1,100)},s)
            fields=("offer_id","merchant_id","name","description","category","unit","price_minor","stock_available","revision","published","image_ref")
            return {"items":[{k:x[k] for k in fields} for x in response["items"] if x.get("published") is True],"next_cursor":response.get("next_cursor")}
        return run(p,project_catalog)
    @router.get("/catalog/{ident}")
    def product(ident:str,p=Depends(principal_dependency)):
        return run(p,lambda s:service.offer(p,ident,s))
    @router.get("/session")
    def session(p=Depends(principal_dependency)):
        return {"user_id":p.get("user_id") if p.get("is_authenticated") else None}
    @router.get("/carts")
    def carts(state:str="ALL",q:str="",p=Depends(principal_dependency)):
        who=actor(p)
        if state not in ("ALL","OPEN","ARCHIVED","ORDERED","PRIVATE","PUBLIC"): fail(422,"invalid filter")
        term=string(q,120,True).strip().casefold()
        def matches(d):
            if d["state"]=="DELETED" or term not in d["name"].casefold(): return False
            if state in ("PRIVATE","PUBLIC"):
                return d["state"]!="ARCHIVED" and d["visibility"]==state
            return state=="ALL" or d["state"]==state
        return run(p,lambda s:[dto(dict(r)) for r in s.execute(select(resources).where(resources.c.owner==who,resources.c.kind=="cart")).mappings() if matches(r["data"])])
    @router.get("/carts/{ident}")
    def cart(ident:str,p=Depends(principal_dependency)):
        def visible(s):
            r=read(s,ident,"cart",actor(p))
            if r["data"]["state"]=="DELETED": fail(404,"cart unavailable")
            return dto(r)
        return run(p,visible)
    @router.post("/carts")
    def new(request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"cart.new",b,lambda s:service.new_cart(p,b,s))
    @router.post("/carts/{ident}/edit")
    def edit(ident:str,request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"cart.edit:"+ident,b,lambda s:service.edit_cart(p,ident,b,s))
    @router.post("/checkout/quote")
    def quote(request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"checkout.quote",b,lambda s:service.quote(p,b,s))
    @router.post("/checkout/confirm")
    def confirm(request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"checkout.confirm",b,lambda s:service.confirm(p,b,s))
    @router.post("/checkout/pay")
    def pay(request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"checkout.pay",b,lambda s:service.pay(p,b,s))
    @router.get("/orders")
    def orders(scope:str="buyer",cursor:str|None=None,limit:int=50,p=Depends(principal_dependency)):
        return run(p,lambda s:service.list_orders(p,{"scope":scope,"cursor":cursor,"limit":limit},s))
    @router.get("/orders/{ident}")
    def order(ident:str,p=Depends(principal_dependency)):
        return run(p,lambda s:service.get_order(p,{"order_id":ident},s))
    @router.post("/orders/{ident}/transition")
    def transition(ident:str,request:Request,b:dict,p=Depends(principal_dependency)):
        return mutate(request,p,"order.transition:"+ident,b,lambda s:service.transition(p,{**b,"order_id":ident},s))
    return router
