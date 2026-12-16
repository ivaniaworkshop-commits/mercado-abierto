"""Sequential ASGI HTTP composition checks. No browser, payment, real delivery, or PG claim."""
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from h00_smoke_app import make_smoke_app
from rio_pey_codi import ama_h01 as h01, ama_h03 as h03

P = "/api/ama/v1/buyer"
A = "/api/ama/v1/account"
def sign(c, mail, label):
    email=f"{label}@example.com"
    r=c.post("/v1/auth/signup",json={"email":email,"password":"fixture-only-passphrase","business_name":"Negocio ficticio"})
    assert r.status_code==201,r.text
    token=next(m["token"] for m in reversed(mail.outbox) if m["email"]==email and m["kind"]=="verify")
    r=c.post("/v1/auth/verify-email",json={"token":token})
    assert r.status_code==200,r.text
    return r.json()
def head(s,key=None):
    return {"X-CSRF-Token":s["csrf_token"],"Idempotency-Key":key or uuid4().hex}
def ok(r):
    assert r.status_code==200,r.text
    return r.json()
def stock(c):
    return next(x for x in ok(c.get(P+"/catalog"))["items"] if x["offer_id"]=="test-offer-a")
def new_cart(c,s):
    return ok(c.post(P+"/carts",json={"name":"Carrito ficticio"},headers=head(s)))
def add(c,s,cart):
    offer=stock(c)
    return c.post(P+"/carts/"+cart["id"]+"/edit",json={"op":"add","offer_id":offer["offer_id"],"qty":2,"offer_revision":offer["revision"],"expected_revision":cart["revision"]},headers=head(s))

def test_buyer_catalog_inventory_account_roundtrip():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-purchase-a"),sign(b,mail,"h00-purchase-b")
            assert stock(a)["stock_available"]==5
            assert a.post(P+"/carts",json={"name":"Cart"},headers={"Idempotency-Key":"no-csrf"}).status_code==403
            cart=new_cart(a,sa)
            assert b.get(P+"/carts/"+cart["id"]).status_code==404
            cart=ok(add(a,sa,cart))
            q=ok(a.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(sa)))
            assert q["total_minor"]==25100
            payload={"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":q["total_minor"]}
            assert b.post(P+"/checkout/confirm",json=payload,headers=head(sb)).status_code==404
            assert a.post(P+"/checkout/confirm",json={**payload,"total_minor":25101},headers=head(sa)).status_code==409
            assert stock(a)["stock_available"]==5
            headers=head(sa,"confirm-once")
            order=ok(a.post(P+"/checkout/confirm",json=payload,headers=headers))
            assert order["state"]=="CONFIRMED_SIMULATED" and order["payment"]=="NOT_ATTEMPTED"
            assert order["total_minor"]==25100
            assert ok(a.post(P+"/checkout/confirm",json=payload,headers=headers))==order
            assert a.post(P+"/checkout/confirm",json={**payload,"total_minor":25101},headers=headers).status_code==409
            assert stock(a)["stock_available"]==3
            oid=order["order_id"]
            assert ok(a.get(A+"/orders/"+oid))==order
            assert ok(a.get(A+"/orders"))["items"]==[order]
            assert ok(b.get(A+"/orders"))["items"]==[]
            assert b.get(A+"/orders/"+oid).status_code==404
            assert a.post(P+"/checkout/pay",json={"order_id":oid,"expected_revision":order["revision"],"accept_simulation":True},headers=head(sa)).status_code==503
            with app.state.h00_test_sessions() as s:
                reserve=s.execute(select(h01.reservations).where(h01.reservations.c.reservation_id==order["reservation_id"])).mappings().one()
                assert reserve["state"]=="CONSUMED"
                row=s.execute(select(h01.offers).where(h01.offers.c.offer_id=="test-offer-a")).mappings().one()
                assert row["stock"]==3 and row["held"]==0
    finally:
        close()

def test_obligation_unknown_never_treated_as_zero():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with TestClient(app,base_url="https://testserver") as a:
            sa=sign(a,mail,"h00-orphan")
            cart=new_cart(a,sa)
            with app.state.h00_test_sessions.begin() as s:
                s.execute(insert(h03.cases).values(id="orphan-fixture",wish_id="missing-wish",kind="TEST",state="OPEN",detail={}))
            assert add(a,sa,cart).status_code==503
            assert ok(a.get(P+"/carts/"+cart["id"]))["lines"]==[]
            assert stock(a)["stock_available"]==5
    finally:
        close()
