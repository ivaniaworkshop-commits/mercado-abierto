import os
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select,update
from harness import make_app,offers,FIX
PREFIX="/api/ama/v1/buyer"
H={"X-Fixture-CSRF":"h02-test-only"}
@pytest.fixture
def app(tmp_path,monkeypatch):
    monkeypatch.setenv("AMA_H02_FIXTURE","1")
    return make_app("sqlite:///"+str(tmp_path/"h02.db"))
def login(app,who="test-buyer-a"):
    c=TestClient(app); assert c.post("/fixture/session/"+who,headers=H).status_code==200
    return c
def post(c,path,b,key=None,status=200):
    r=c.post(PREFIX+path,json=b,headers={**H,"Idempotency-Key":key or uuid4().hex})
    assert r.status_code==status,r.text
    return r.json()
def cart(c,qty=2,offer="test-offer-a"):
    x=post(c,"/carts",{"name":"Lista"})
    return post(c,"/carts/"+x["id"]+"/edit",{"op":"add","expected_revision":x["revision"],"offer_id":offer,"qty":qty,"offer_revision":1})
def quote(c,x):
    return post(c,"/checkout/quote",{"cart_id":x["id"],"expected_revision":x["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"})
def confirm_body(q):
    return {"quote_id":q["id"],"expected_revision":q["revision"],"total_minor":q["total_minor"],"accept":True}
def test_vertical_and_replay(app):
    guest=TestClient(app)
    assert guest.get(PREFIX+"/catalog?q=Producto").json()["items"][0]["offer_id"]=="test-offer-a"
    post(guest,"/carts",{"name":"denied"},status=401)
    a=login(app); b=login(app,"test-buyer-b")
    x=cart(a); assert b.get(PREFIX+"/carts").json()==[]
    assert b.get(PREFIX+"/carts/"+x["id"]).status_code==404
    q=quote(a,x); body=confirm_body(q)
    post(a,"/checkout/confirm",{**body,"accept":False},status=409)
    order=post(a,"/checkout/confirm",body,"same")
    assert order["state"]=="CONFIRMED_SIMULATED" and order["payment"]=="NOT_ATTEMPTED"
    assert post(a,"/checkout/confirm",body,"same")==order
    post(a,"/checkout/confirm",{**body,"total_minor":1},"same",409)
    post(a,"/checkout/confirm",body,status=409)
    assert a.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==3
    assert b.get(PREFIX+"/orders/"+order["order_id"]).status_code==404
    seller=login(app,"test-seller-a"); other=login(app,"test-seller-b")
    projection=seller.get(PREFIX+"/orders/"+order["order_id"]).json()
    assert "quote" not in projection and "note" not in projection["lines"][0]
    assert other.get(PREFIX+"/orders/"+order["order_id"]).status_code==404
    paid=post(a,"/checkout/pay",{"order_id":order["order_id"],"expected_revision":order["revision"],"accept_simulation":True})
    assert paid["simulation"]["bank_settlement"]=="NOT_VERIFIED"
    updated=post(seller,"/orders/"+order["order_id"]+"/transition",{"group_id":projection["groups"][0]["group_id"],"expected_revision":paid["revision"],"next_state":"PROCESSING_SIMULATED"})
    assert updated["state"]=="PROCESSING_SIMULATED"
    # Rebuild app using same disk DB, retaining test cookie only in test client.
    url=str(app.state.engine.url); app.state.engine.dispose()
    restarted=make_app(url)
    a2=login(restarted)
    assert a2.get(PREFIX+"/orders/"+order["order_id"]).json()["state"]=="PROCESSING_SIMULATED"
    assert a2.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==3

def test_cart_ops_guards(app):
    a=login(app); b=login(app,"test-buyer-b"); x=cart(a); y=post(a,"/carts",{"name":"B"})
    path="/carts/"+x["id"]+"/edit"
    post(a,path,{"op":"qty","offer_id":"test-offer-a","qty":0,"expected_revision":x["revision"]},status=422)
    post(a,path,{"op":"qty","offer_id":"test-offer-a","qty":True,"expected_revision":x["revision"]},status=422)
    post(a,path,{"op":"qty","offer_id":"test-offer-a","qty":9,"expected_revision":x["revision"]},status=409)
    post(a,path,{"op":"info","name":"stale","expected_revision":1},status=409)
    post(b,path,{"op":"clear","confirm":True,"expected_revision":x["revision"]},status=404)
    post(a,path,{"op":"merge","target_id":y["id"],"target_revision":y["revision"],"expected_revision":x["revision"]},status=422)
    z=post(a,path,{"op":"copy","target_id":y["id"],"target_revision":y["revision"],"expected_revision":x["revision"],"confirm":True})
    assert z["target"]["lines"]==x["lines"]
    post(a,path,{"op":"merge","target_id":y["id"],"target_revision":y["revision"],"expected_revision":x["revision"],"confirm":True},status=409)
    z=post(a,path,{"op":"merge","target_id":y["id"],"target_revision":z["target"]["revision"],"expected_revision":x["revision"],"confirm":True})
    assert z["source"]["state"]=="ARCHIVED" and z["target"]["lines"][0]["qty"]==4
    app.state.ports["wishes.obligations"]=lambda p,b,s:{"has_open_case":True}
    post(a,"/carts/"+y["id"]+"/edit",{"op":"delete","expected_revision":z["target"]["revision"],"confirm":True},status=409)

def test_quote_stock_expiry_and_rollback(app):
    a=login(app); x=cart(a); q=quote(a,x)
    with app.state.ports["h02.uow"]() as s:
        o=dict(s.execute(select(offers.c.data).where(offers.c.id=="test-offer-a")).scalar_one())
        s.execute(update(offers).where(offers.c.id=="test-offer-a").values(data={**o,"price_minor":13000,"revision":2}))
    post(a,"/checkout/confirm",confirm_body(q),status=409)
    assert a.get(PREFIX+"/orders").json()["items"]==[]
    x=post(a,"/carts/"+x["id"]+"/edit",{"op":"reprice","expected_revision":x["revision"]})
    q=quote(a,x)
    real=app.state.ports["catalog.commit"]
    from fastapi import HTTPException
    def bad(*args): raise HTTPException(503,"injected fixture failure")
    app.state.ports["catalog.commit"]=bad
    post(a,"/checkout/confirm",confirm_body(q),"rollback",503)
    assert a.get(PREFIX+"/orders").json()["items"]==[]
    assert a.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==5
    app.state.ports["catalog.commit"]=real
    order=post(a,"/checkout/confirm",confirm_body(q),"rollback")
    assert order["total_minor"]==26000

def test_expiration(tmp_path,monkeypatch):
    monkeypatch.setenv("AMA_H02_FIXTURE","1")
    t=[datetime(2026,12,15,tzinfo=timezone.utc)]
    app=make_app("sqlite:///"+str(tmp_path/"clock.db"),clock=lambda:t[0])
    a=login(app); x=cart(a); q=quote(a,x)
    t[0]+=timedelta(minutes=6)
    post(a,"/checkout/confirm",confirm_body(q),status=409)
    assert a.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==5
    p=FIX["principals"][0]; ports=app.state.ports
    with ports["h02.uow"]() as s:
        h=ports["catalog.reserve"](p,{"lines":[{"offer_id":"test-offer-a","qty":1,"expected_revision":1}],"expires_at":(t[0]+timedelta(seconds=1)).isoformat(),"operation_id":"hold-test"},s)
    t[0]+=timedelta(seconds=2)
    with ports["h02.uow"]() as s:
        payload={"reservation_id":h["reservation_id"],"operation_id":"expire"}
        assert ports["catalog.release"](p,payload,s)=={"state":"EXPIRED"}
        assert ports["catalog.release"](p,payload,s)=={"state":"EXPIRED"}

def test_no_csrf_and_gate(app):
    a=login(app)
    assert a.post(PREFIX+"/carts",json={"name":"x"},headers={"Idempotency-Key":"x"}).status_code==403
    x=cart(a); q=quote(a,x); o=post(a,"/checkout/confirm",confirm_body(q))
    app.state.ports["h02.simulation_enabled"]=False
    post(a,"/checkout/pay",{"order_id":o["order_id"],"expected_revision":o["revision"],"accept_simulation":True},status=503)

@pytest.mark.skipif(not os.getenv("AMA_H02_PG"),reason="requires disposable PostgreSQL service")
def test_postgres_concurrent_stock(monkeypatch):
    monkeypatch.setenv("AMA_H02_FIXTURE","1")
    app=make_app(os.environ["AMA_H02_PG"])
    a=login(app); b=login(app,"test-buyer-b")
    qa=quote(a,cart(a,4)); qb=quote(b,cart(b,4))
    def submit(pair):
        c,q=pair
        return c.post(PREFIX+"/checkout/confirm",json=confirm_body(q),headers={**H,"Idempotency-Key":uuid4().hex}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(submit,[(a,qa),(b,qb)]))
    assert sorted(results)==[200,409]
    assert a.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==1
    # Same authenticated actor, exact same key/body and two concurrent clients.
    a2=login(app)
    q=quote(a,cart(a,1,"test-offer-b"))
    body=confirm_body(q)
    def replay(c):
        return c.post(PREFIX+"/checkout/confirm",json=body,headers={**H,"Idempotency-Key":"concurrent-same-key"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(replay,[a,a2]))
    assert [r.status_code for r in responses]==[200,200]
    assert responses[0].json()==responses[1].json()
    assert a.get(PREFIX+"/catalog/test-offer-b").json()["stock_available"]==2


def test_multimerchant_projection_and_missing_gate(app):
    a=login(app); x=cart(a,1)
    x=post(a,"/carts/"+x["id"]+"/edit",{"op":"add","offer_id":"test-offer-b","qty":1,"offer_revision":1,"expected_revision":x["revision"]})
    q=quote(a,x)
    app.state.ports["h02.sandbox_enabled"]=False
    post(a,"/checkout/confirm",confirm_body(q),status=503)
    app.state.ports["h02.sandbox_enabled"]=True
    o=post(a,"/checkout/confirm",confirm_body(q))
    assert len(o["groups"])==2 and o["total_minor"]==21550
    sa=login(app,"test-seller-a"); sb=login(app,"test-seller-b")
    oa=sa.get(PREFIX+"/orders/"+o["order_id"]).json()
    ob=sb.get(PREFIX+"/orders/"+o["order_id"]).json()
    assert [l["offer_id"] for l in oa["lines"]]==["test-offer-a"]
    assert [l["offer_id"] for l in ob["lines"]]==["test-offer-b"]
    post(sa,"/orders/"+o["order_id"]+"/transition",{"group_id":ob["groups"][0]["group_id"],"expected_revision":o["revision"],"next_state":"PROCESSING_SIMULATED"},status=404)
    assert "quote" not in sa.get(PREFIX+"/orders?scope=seller").json()["items"][0]

def test_unknown_obligations_and_catalog_projection(app):
    a=login(app)
    original=app.state.ports["catalog.list_offers"]
    def contaminated(p,b,s):
        r=original(p,b,s)
        return {**r,"items":[{**o,"private_note":"must not leak"} for o in r["items"]]}
    app.state.ports["catalog.list_offers"]=contaminated
    assert "private_note" not in a.get(PREFIX+"/catalog").json()["items"][0]
    x=cart(a)
    del app.state.ports["wishes.obligations"]
    post(a,"/carts/"+x["id"]+"/edit",{"op":"clear","confirm":True,"expected_revision":x["revision"]},status=503)
    assert a.get(PREFIX+"/carts/"+x["id"]).json()==x


def test_cart_history_and_lifecycle(app):
    a=login(app); x=cart(a,1); path="/carts/"+x["id"]+"/edit"
    def action(op,**kwargs):
        nonlocal x
        x=post(a,path,{"op":op,"expected_revision":x["revision"],**kwargs})
        return x
    action("info",name="Proyecto",notes="privado",budget_minor=50000)
    action("line_note",offer_id="test-offer-a",note="nota por línea")
    action("replace",offer_id="test-offer-a",replacement_id="test-offer-b",offer_revision=1,confirm=True)
    assert x["lines"][0]["offer_id"]=="test-offer-b"
    action("restore",history_index=len(x["history"])-1,confirm=True)
    assert x["lines"][0]["offer_id"]=="test-offer-a"
    action("sort",field="name")
    copy=post(a,path,{"op":"duplicate","expected_revision":x["revision"],"confirm":True,"name":"Copia"})
    assert copy["visibility"]=="PRIVATE" and copy["id"]!=x["id"]
    action("archive",confirm=True)
    assert [c["id"] for c in a.get(PREFIX+"/carts?state=ARCHIVED").json()]==[x["id"]]
    action("reopen")
    action("clear",confirm=True)
    assert not x["lines"]
    action("delete",confirm=True)
    assert a.get(PREFIX+"/carts/"+x["id"]).status_code==404

def test_order_ports_caller_owned_transaction(app):
    a=login(app); x=cart(a,1)
    p=FIX["principals"][0]; b=FIX["principals"][1]
    s1=FIX["principals"][2]; s2=FIX["principals"][3]
    ports=app.state.service.order_ports()
    body={"origin_type":"CART","origin_id":x["id"],"lines":[{"offer_id":"test-offer-a","qty":1,"expected_revision":1}],"operation_id":"draft1"}
    with app.state.ports["h02.uow"]() as s:
        d=ports["orders.create_draft"](p,body,s)
        assert d["state"]=="DRAFT"
        assert ports["orders.create_draft"](p,body,s)==d
    with app.state.ports["h02.uow"]() as s:
        o=ports["orders.get"](s1,{"order_id":d["order_id"]},s)
        assert o["lines"][0]["merchant_id"]=="test-merchant-a"
        assert not ports["orders.list"](s2,{"scope":"seller","limit":10},s)["items"]
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as e:
            ports["orders.get"](b,{"order_id":d["order_id"]},s)
        assert e.value.status_code==404
    with app.state.ports["h02.uow"]() as s:
        o=ports["orders.transition"](p,{"order_id":d["order_id"],"group_id":o["groups"][0]["group_id"],"expected_revision":d["revision"],"next_state":"CANCELLED","operation_id":"cancel1"},s)
        assert o["state"]=="CANCELLED"
    assert a.get(PREFIX+"/catalog/test-offer-a").json()["stock_available"]==5
