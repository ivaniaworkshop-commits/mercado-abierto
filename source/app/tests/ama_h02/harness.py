"""Test-only standalone composition. Never imported by production."""
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import create_engine, MetaData, Table, Column, String, Integer, JSON, select, insert, update
from sqlalchemy.orm import sessionmaker
from rio_pey_codi.ama_h02 import build_router, metadata, Buyer

ROOT=Path(__file__).resolve().parents[4]
FIX=json.loads((ROOT/"docs/ama/parallel/r001/FIXTURES.json").read_text())
PRINCIPALS={x["user_id"]:x for x in FIX["principals"]}
fm=MetaData()
offers=Table("ama_h02_fixture_offer",fm,Column("id",String(64),primary_key=True),Column("data",JSON,nullable=False))
holds=Table("ama_h02_fixture_hold",fm,Column("id",String(64),primary_key=True),Column("operation",String(128),unique=True,nullable=False),Column("data",JSON,nullable=False))

def now(): return datetime.now(timezone.utc)
def die(code,msg): raise HTTPException(code,msg)

def make_app(db_url, *, clock=now, simulation=True, overrides=None):
    if os.getenv("AMA_H02_FIXTURE")!="1":
        raise RuntimeError("fixture mode explicitly required")
    # PostgreSQL must be an explicitly named disposable test DB, not a production DSN.
    if not (db_url.startswith("sqlite:///") or db_url.startswith("postgresql+psycopg://ama:ama@localhost:5432/ama_h02_test")):
        raise RuntimeError("only isolated fixture database allowed")
    engine=create_engine(db_url)
    metadata.create_all(engine); fm.create_all(engine)
    factory=sessionmaker(engine)
    with factory.begin() as s:
        for o in FIX["offers"]:
            if s.execute(select(offers.c.id).where(offers.c.id==o["offer_id"])).first() is None:
                s.execute(insert(offers).values(id=o["offer_id"],data=o))
    def get(p,b,s):
        r=s.execute(select(offers.c.data).where(offers.c.id==b["offer_id"])).scalar_one_or_none()
        if r is None: die(404,"offer unavailable")
        return dict(r)
    def listing(p,b,s):
        items=[dict(x) for x in s.execute(select(offers.c.data).order_by(offers.c.id)).scalars()
               if x["published"] and b.get("query","").casefold() in (x["name"]+" "+x["description"]).casefold()
               and (not b.get("category") or x["category"]==b["category"])
               and (not b.get("cursor") or x["offer_id"]>b["cursor"])]
        n=b.get("limit",20)
        return {"items":items[:n],"next_cursor":items[n-1]["offer_id"] if len(items)>n else None}
    def lock_offer(s,ident):
        x=s.execute(select(offers.c.data).where(offers.c.id==ident).with_for_update()).scalar_one_or_none()
        if x is None: die(404,"offer missing")
        return dict(x)
    def reserve(p,b,s):
        previous=s.execute(select(holds.c.id,holds.c.data).where(holds.c.operation==b["operation_id"])).first()
        if previous:
            if previous.data["lines"]!=b["lines"] or previous.data["expires_at"]!=b["expires_at"]: die(409,"reservation mismatch")
            return {"reservation_id":previous.id,**previous.data}
        expiry=datetime.fromisoformat(b["expires_at"])
        if expiry<=clock(): die(409,"expired")
        lines=sorted(b["lines"],key=lambda x:x["offer_id"])
        for l in lines:
            o=lock_offer(s,l["offer_id"])
            active=sum(x["qty"] for h in s.execute(select(holds.c.data)).scalars()
                       if h["state"]=="HELD" and datetime.fromisoformat(h["expires_at"])>clock()
                       for x in h["lines"] if x["offer_id"]==l["offer_id"])
            if not o["published"] or o["revision"]!=l["expected_revision"] or o["stock_available"]-active<l["qty"]:
                die(409,"stock or revision changed")
        ident=uuid4().hex
        d={"state":"HELD","lines":lines,"expires_at":b["expires_at"],"owner":p["user_id"]}
        s.execute(insert(holds).values(id=ident,operation=b["operation_id"],data=d))
        return {"reservation_id":ident,**d}
    def hold(p,b,s):
        d=s.execute(select(holds.c.data).where(holds.c.id==b["reservation_id"]).with_for_update()).scalar_one_or_none()
        if not d or d["owner"]!=p["user_id"]: die(404,"hold unavailable")
        return dict(d)
    def commit(p,b,s):
        d=hold(p,b,s)
        if d["state"]=="CONSUMED": return {"state":"CONSUMED"}
        if d["state"]!="HELD" or datetime.fromisoformat(d["expires_at"])<=clock(): die(409,"hold unavailable")
        for l in d["lines"]:
            o=lock_offer(s,l["offer_id"])
            if o["stock_available"]<l["qty"] or o["revision"]!=l["expected_revision"]: die(409,"stock conflict")
            o["stock_available"]-=l["qty"]; o["revision"]+=1
            s.execute(update(offers).where(offers.c.id==l["offer_id"]).values(data=o))
        s.execute(update(holds).where(holds.c.id==b["reservation_id"]).values(data={**d,"state":"CONSUMED"}))
        return {"state":"CONSUMED"}
    def release(p,b,s):
        d=hold(p,b,s)
        if d["state"]=="CONSUMED": die(409,"consumed hold")
        state=d["state"] if d["state"]!="HELD" else ("EXPIRED" if datetime.fromisoformat(d["expires_at"])<=clock() else "RELEASED")
        s.execute(update(holds).where(holds.c.id==b["reservation_id"]).values(data={**d,"state":state}))
        return {"state":state}
    def quote(p,b,s):
        groups=sorted({l["merchant_id"] for l in b["lines"]})
        return {"quote_id":uuid4().hex,"groups":groups,"cost_minor":0 if b["delivery_mode"]=="PICKUP" else 2500*len(groups),
                "expires_at":(clock()+timedelta(minutes=5)).isoformat(),"revision":1,"mode":"SIMULATED"}
    def pay(p,b,s):
        return {"simulation_id":b["operation_id"],"state":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED"}
    ports={"h02.uow":factory.begin,"h02.clock":clock,"h02.sandbox_enabled":True,"catalog.get_offer":get,"catalog.list_offers":listing,
           "catalog.reserve":reserve,"catalog.release":release,"catalog.commit":commit,
           "logistics.quote":quote,"payment.simulate":pay,"h02.simulation_enabled":simulation,
           "wishes.obligations":lambda p,b,s:{"pending_minor":0,"confirmed_minor":0,"unapplied_minor":0,"has_open_case":False},
           "h02.authorize_rfq":lambda p,b,s:{"authorized":p["user_id"]==FIX["rfq"]["owner_id"] and b["origin_id"]==FIX["rfq"]["rfq_id"]}}
    # Independent fixed award fixture; never authorize by echoing the requested snapshot.
    award={"award_id":"test-award-v2","award_revision":2,"quote_id":"test-quote-v2","quote_revision":1,
           "currency":"MXN","quote_total_minor":16000,
           "lines":[{"offer_id":"test-offer-a","qty":2,"expected_revision":1,"unit_price_minor":8000,"line_total_minor":16000}]}
    award_expires=(clock()+timedelta(minutes=5)).isoformat()
    def authorize_award(p,b,s):
        if s is None: die(503,"fixture uow required")
        if p["user_id"]!="test-buyer-a" or b["origin_id"]!="test-rfq-a": die(403,"award not owned")
        return {"authorized":True,"owner_id":"test-buyer-a","origin_id":"test-rfq-a",
                "price_snapshot":award,"expires_at":award_expires}
    def reverse(p,b,s):
        # Test-only H01 equivalent, verify actual locked H02 group, then original reservation.
        authorization=Buyer(ports).reverse_authorization(p,b,s)
        d=hold(p,b,s)
        if d["state"]!="CONSUMED": die(409,"consumption required")
        prior=dict(d.get("reversals",{}))
        group=b["group_id"]
        receipt={"state":"REVERSED",**{k:authorization[k] for k in ("order_id","group_id","reservation_id","lines")}}
        if group in prior:
            if prior[group]!=receipt: die(409,"reversal conflict")
            return prior[group]
        consumed={l["offer_id"]:l["qty"] for l in d["lines"]}
        for rec in prior.values():
            for l in rec["lines"]: consumed[l["offer_id"]]-=l["qty"]
        for l in receipt["lines"]:
            if l["qty"]>consumed.get(l["offer_id"],0): die(409,"reversal exceeds consumption")
        for l in receipt["lines"]:
            o=lock_offer(s,l["offer_id"])
            o["stock_available"]+=l["qty"]; o["revision"]+=1
            s.execute(update(offers).where(offers.c.id==l["offer_id"]).values(data=o))
        prior[group]=receipt
        s.execute(update(holds).where(holds.c.id==b["reservation_id"]).values(data={**d,"reversals":prior}))
        return receipt
    ports["h02.authorize_rfq_award"]=authorize_award
    ports["catalog.reverse_consumption"]=reverse
    ports.update(overrides or {})
    def principal(request:Request):
        ident=request.cookies.get("ama_fixture")
        p=PRINCIPALS.get(ident,PRINCIPALS[None])
        if request.method not in ("GET","HEAD") and request.headers.get("X-Fixture-CSRF")!="h02-test-only":
            die(403,"fixture CSRF")
        return p
    app=FastAPI()
    app.include_router(build_router(ports=ports,principal_dependency=principal))
    @app.get("/",response_class=HTMLResponse)
    def ui():
        return (ROOT/"source/app/rio_pey_codi/static/ama/h02/index.html").read_text()
    @app.post("/fixture/session/{ident}")
    def login(ident:str,request:Request):
        if request.headers.get("X-Fixture-CSRF")!="h02-test-only": die(403,"fixture CSRF")
        if ident not in PRINCIPALS or ident is None: die(404,"unknown fixture")
        from fastapi.responses import JSONResponse
        response=JSONResponse({"user_id":ident})
        response.set_cookie("ama_fixture",ident,httponly=True,samesite="strict")
        return response
    @app.get("/fixture/session")
    def session(request:Request):
        return {"user_id":principal(request)["user_id"]}
    app.state.engine=engine; app.state.ports=ports; app.state.service=Buyer(ports)
    return app

def standalone():
    return make_app(os.environ["AMA_H02_DB"])
