"""Contract v2, synthetic-only, no real providers or payment."""
import os
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from harness import make_app, FIX, holds
from rio_pey_codi.ama_h02 import resources
from test_buyer import app, login, cart, post, PREFIX, H, confirm_body
from test_review_delta03 import fetch, stocks

A=FIX["principals"][0]
B=FIX["principals"][1]
GUEST=FIX["principals"][-1]
AWARD={"origin_type":"RFQ","origin_id":"test-rfq-a","operation_id":"award-op",
       "award_id":"test-award-v2","award_revision":2,"quote_id":"test-quote-v2","quote_revision":1,
       "currency":"MXN","quote_total_minor":16000,
       "lines":[{"offer_id":"test-offer-a","qty":2,"expected_revision":1,"unit_price_minor":8000,"line_total_minor":16000}]}

def invoke(app,name,p,b):
    with app.state.ports["h02.uow"]() as s:
        return app.state.service.order_ports()[name](p,b,s)

def denied(app,name,p,b,code):
    with pytest.raises(HTTPException) as e:
        invoke(app,name,p,b)
    assert e.value.status_code==code

def test_rfq_v2_accepted_price_authority_and_rollback(app):
    a=login(app)
    before=stocks(a)
    ports=app.state.ports
    auth=ports.pop("h02.authorize_rfq_award")
    denied(app,"orders.create_draft",A,AWARD,503)
    ports["h02.authorize_rfq_award"]=auth
    denied(app,"orders.create_draft",B,AWARD,403)
    denied(app,"orders.create_draft",A,{**AWARD,"award_id":"unknown"},409)
    denied(app,"orders.create_draft",A,{**AWARD,"quote_revision":2},409)
    denied(app,"orders.create_draft",A,{**AWARD,"quote_total_minor":16001},422)
    denied(app,"orders.create_draft",A,{**AWARD,"lines":[{**AWARD["lines"][0],"line_total_minor":1}]},422)
    denied(app,"orders.create_draft",A,{**AWARD,"lines":[AWARD["lines"][0],AWARD["lines"][0]]},422)
    def expired(p,b,s):
        return {**auth(p,b,s),"expires_at":"2020-01-01T00:00:00+00:00"}
    ports["h02.authorize_rfq_award"]=expired
    denied(app,"orders.create_draft",A,AWARD,409)
    ports["h02.authorize_rfq_award"]=auth
    def mutate_nested(p,b,s):
        trusted=auth(p,b,s)
        b["price_snapshot"]["lines"][0]["unit_price_minor"]=1
        return {**trusted,"price_snapshot":b["price_snapshot"]}
    ports["h02.authorize_rfq_award"]=mutate_nested
    denied(app,"orders.create_draft",A,AWARD,409)
    ports["h02.authorize_rfq_award"]=auth
    with pytest.raises(RuntimeError):
        with ports["h02.uow"]() as s:
            app.state.service.order_ports()["orders.create_draft"](A,AWARD,s)
            raise RuntimeError("caller rollback")
    assert a.get(PREFIX+"/orders").json()["items"]==[]
    assert stocks(a)==before
    result=invoke(app,"orders.create_draft",A,AWARD)
    assert result["state"]=="DRAFT" and result["merchandise_total_minor"]==16000
    assert result["price_snapshot"]=={k:AWARD[k] for k in ("award_id","award_revision","quote_id","quote_revision","currency","quote_total_minor","lines")}
    assert invoke(app,"orders.create_draft",A,AWARD)==result
    denied(app,"orders.create_draft",A,{**AWARD,"quote_total_minor":16001},409)
    denied(app,"orders.create_draft",A,{**AWARD,"operation_id":"new-key"},409)
    order=invoke(app,"orders.get",A,{"order_id":result["order_id"]})
    assert order["lines"][0]["price_minor"]==8000 and order["lines"][0]["line_total_minor"]==16000
    assert "quote" not in order and "total_minor" not in order
    assert stocks(a)==before
    url=str(app.state.engine.url);app.state.engine.dispose()
    restarted=make_app(url)
    assert invoke(restarted,"orders.get",A,{"order_id":result["order_id"]})==order

def test_carts_list_projection_pagination_legacy_timestamp(app):
    a,b=login(app),login(app,"test-buyer-b")
    x=cart(a,1)
    y=post(a,"/carts",{"name":"Second"})
    z=post(a,"/carts",{"name":"Deleted"})
    post(a,"/carts/"+z["id"]+"/edit",{"op":"delete","confirm":True,"expected_revision":z["revision"]})
    foreign=cart(b,1)
    x=post(a,"/carts/"+x["id"]+"/edit",{"op":"info","name":"Private","notes":"never leak note","expected_revision":x["revision"]})
    assert datetime.fromisoformat(x["updated_at"]).utcoffset()==timedelta(0)
    # Model an actual pre-v2 record without a timestamp, no invented migration time.
    with app.state.ports["h02.uow"]() as s:
        old=dict(s.execute(select(resources.c.data).where(resources.c.id==y["id"])).scalar_one())
        del old["updated_at"]
        s.execute(update(resources).where(resources.c.id==y["id"]).values(data=old))
    first=invoke(app,"carts.list",A,{"scope":"own","limit":1})
    second=invoke(app,"carts.list",A,{"scope":"own","limit":1,"cursor":first["next_cursor"]})
    items=first["items"]+second["items"]
    assert [i["cart_id"] for i in items]==sorted([x["id"],y["id"]])
    assert second["next_cursor"] is None
    assert all(set(i)=={"cart_id","name","state","revision","line_count","updated_at"} for i in items)
    assert next(i for i in items if i["cart_id"]==y["id"])["updated_at"] is None
    assert next(i for i in items if i["cart_id"]==x["id"])["updated_at"]==x["updated_at"]
    assert "never leak note" not in str(items)
    assert [i["cart_id"] for i in invoke(app,"carts.list",B,{"scope":"own","limit":10})["items"]]==[foreign["id"]]
    denied(app,"carts.list",GUEST,{"scope":"own"},401)
    for bad in [{"scope":"public"},{"scope":"own","limit":0},{"scope":"own","limit":True},{"scope":"own","cursor":""}]:
        denied(app,"carts.list",A,bad,422)
    with pytest.raises(HTTPException) as e:
        app.state.service.order_ports()["carts.list"](A,{"scope":"own"},None)
    assert e.value.status_code==503
    snap=invoke(app,"cart_snapshot",A,{"cart_id":x["id"]})
    assert snap=={"cart_id":x["id"],"owner_id":A["user_id"],"revision":x["revision"],
                 "lines":[{k:x["lines"][0][k] for k in ("offer_id","qty","expected_revision")}]}
    denied(app,"cart_snapshot",B,{"cart_id":x["id"]},404)
    denied(app,"cart_snapshot",A,{"cart_id":z["id"]},404)
    url=str(app.state.engine.url);app.state.engine.dispose()
    restarted=make_app(url)
    assert invoke(restarted,"carts.list",A,{"scope":"own","limit":10})["items"]==items

def create_order(app,a):
    # Dynamic catalog revision makes PG tests independent of prior suite's stock race.
    x=post(a,"/carts",{"name":"v2 groups"})
    for oid in ("test-offer-a","test-offer-b"):
        o=a.get(PREFIX+"/catalog/"+oid).json()
        assert o["stock_available"]>=1
        x=post(a,"/carts/"+x["id"]+"/edit",{"op":"add","offer_id":oid,"qty":1,"offer_revision":o["revision"],"expected_revision":x["revision"]})
    q=post(a,"/checkout/quote",{"cart_id":x["id"],"expected_revision":x["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"})
    return post(a,"/checkout/confirm",confirm_body(q))

def cancel_body(order,merchant):
    return {"group_id":next(g["group_id"] for g in order["groups"] if g["merchant_id"]==merchant),"expected_revision":order["revision"],"next_state":"CANCELLED"}

def order_path(order): return "/orders/"+order["order_id"]+"/transition"

def test_group_reverse_exact_and_rollback(app):
    a,b=login(app),login(app,"test-buyer-b")
    seller=login(app,"test-seller-a")
    initial=stocks(a)
    order=create_order(app,a); path=order_path(order)
    body=cancel_body(order,"test-merchant-a")
    assert stocks(a)==[n-1 for n in initial]
    post(b,path,body,status=404)
    post(seller,path,body,status=409)
    post(a,path,{**body,"expected_revision":1},status=409)
    reverse=app.state.ports.pop("catalog.reverse_consumption")
    post(a,path,body,status=503)
    def bad_receipt(p,b,s):
        result=reverse(p,b,s)
        return {**result,"lines":[]}
    app.state.ports["catalog.reverse_consumption"]=bad_receipt
    post(a,path,body,"reverse-retry",503)
    assert stocks(a)==[n-1 for n in initial]
    assert a.get(PREFIX+"/orders/"+order["order_id"]).json()==order
    app.state.ports["catalog.reverse_consumption"]=reverse
    first=post(a,path,body,"reverse-retry")
    assert first["state"]=="MIXED_SIMULATED"
    assert stocks(a)==[initial[0],initial[1]-1]
    assert first["reversals"][body["group_id"]]["lines"]==[{"offer_id":"test-offer-a","qty":1}]
    assert post(a,path,body,"reverse-retry")==first
    allocation=first["reversals"][body["group_id"]]
    historical={k:allocation[k] for k in ("order_id","group_id","reservation_id","lines")}
    assert invoke(app,"h02.reverse_authorization",A,historical)=={"authorized":True,"actor":A["user_id"],**historical}
    with app.state.ports["h02.uow"]() as s:
        assert reverse(A,{**historical,"operation_id":"historical-replay"},s)==allocation
    denied(app,"h02.reverse_authorization",A,{**historical,"lines":[{"offer_id":"test-offer-a","qty":2}]},403)
    assert stocks(a)==[initial[0],initial[1]-1]
    post(a,path,{**body,"expected_revision":first["revision"]},status=409)
    second=post(a,path,cancel_body(first,"test-merchant-b"))
    assert second["state"]=="CANCELLED" and len(second["reversals"])==2
    assert second["total_minor"]==order["total_minor"] and second["payment"]=="NOT_ATTEMPTED"
    assert stocks(a)==initial
    with app.state.ports["h02.uow"]() as s:
        original=s.execute(select(holds.c.data).where(holds.c.id==order["reservation_id"])).scalar_one()
        assert original["state"]=="CONSUMED" and len(original["reversals"])==2
    url=str(app.state.engine.url);app.state.engine.dispose()
    restarted=login(make_app(url))
    assert restarted.get(PREFIX+"/orders/"+order["order_id"]).json()==second
    assert stocks(restarted)==initial

def test_reverse_denies_processing_paid_and_forged_allocation(app):
    a=login(app);seller=login(app,"test-seller-a")
    initial=stocks(a)
    order=create_order(app,a);path=order_path(order)
    group=cancel_body(order,"test-merchant-a")["group_id"]
    denied(app,"h02.reverse_authorization",A,{"order_id":order["order_id"],"group_id":group,
        "reservation_id":order["reservation_id"],"lines":[{"offer_id":"test-offer-b","qty":1}]},403)
    processed=post(seller,path,{"group_id":group,"expected_revision":order["revision"],"next_state":"PROCESSING_SIMULATED"})
    post(a,path,{"group_id":group,"expected_revision":processed["revision"],"next_state":"CANCELLED"},status=409)
    # Other group remains eligible, but processing group does not get credited.
    assert stocks(a)==[n-1 for n in initial]
    second=create_order(app,a)
    paid=post(a,"/checkout/pay",{"order_id":second["order_id"],"expected_revision":second["revision"],"accept_simulation":True})
    post(a,order_path(second),cancel_body(paid,"test-merchant-a"),status=409)
    assert stocks(a)==[n-2 for n in initial]

@pytest.mark.skipif(not os.getenv("AMA_H02_PG"),reason="requires disposable PostgreSQL")
def test_pg_group_reverse_race_and_restart(monkeypatch):
    monkeypatch.setenv("AMA_H02_FIXTURE","1")
    app=make_app(os.environ["AMA_H02_PG"])
    a,a2=login(app),login(app)
    initial=stocks(a);order=create_order(app,a);path=order_path(order)
    body=cancel_body(order,"test-merchant-a")
    original=app.state.ports["catalog.reverse_consumption"]
    def fail_after_credit(p,b,s):
        result=original(p,b,s)
        return {**result,"lines":[]}
    app.state.ports["catalog.reverse_consumption"]=fail_after_credit
    post(a,path,body,"pg-failed-"+order["order_id"],503)
    assert stocks(a)==[n-1 for n in initial]
    assert a.get(PREFIX+"/orders/"+order["order_id"]).json()==order
    app.state.ports["catalog.reverse_consumption"]=original
    def submit(c):
        return c.post(PREFIX+path,json=body,headers={**H,"Idempotency-Key":"pg-reverse-"+order["order_id"]})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(submit,[a,a2]))
    assert [r.status_code for r in responses]==[200,200]
    assert responses[0].json()==responses[1].json()
    first=responses[0].json()
    assert stocks(a)==[initial[0],initial[1]-1]
    post(a,path,{**body,"expected_revision":first["revision"]},status=409)
    body_b=cancel_body(first,"test-merchant-b")
    def submit_distinct(pair):
        i,c=pair
        return c.post(PREFIX+path,json=body_b,headers={**H,"Idempotency-Key":"pg-distinct-"+order["order_id"]+"-"+str(i)})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(submit_distinct,enumerate([a,a2])))
    assert sorted(r.status_code for r in responses)==[200,409]
    last=next(r.json() for r in responses if r.status_code==200)
    assert last["state"]=="CANCELLED" and stocks(a)==initial
    # Reuse the explicit disposable DSN; SQLAlchemy str(URL) redacts password.
    url=os.environ["AMA_H02_PG"];app.state.engine.dispose()
    restarted=login(make_app(url))
    assert restarted.get(PREFIX+"/orders/"+order["order_id"]).json()==last
    assert stocks(restarted)==initial


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
def test_browser_explicit_group_cancel_and_reload(app):
    import socket
    import threading
    import time
    import uvicorn
    from playwright.sync_api import sync_playwright, expect
    a=login(app);initial=stocks(a);order=create_order(app,a)
    group_a=cancel_body(order,"test-merchant-a")["group_id"]
    group_b=cancel_body(order,"test-merchant-b")["group_id"]
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.listen()
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_context().new_page()
            page.on("dialog",lambda d:d.accept())
            page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_test_id("login").click()
            expect(page.locator("#identity")).to_contain_text("test-buyer-a")
            expect(page.get_by_test_id("status")).to_have_text("OK")
            page.locator("#orders").click()
            page.locator("#orderSelect").select_option(order["order_id"])
            page.locator("#orderDetail").click()
            expect(page.locator("#cancelGroup option")).to_have_count(3)
            page.locator("#cancelDraft").click()
            expect(page.get_by_test_id("status")).to_have_text("Elige grupo elegible")
            assert stocks(a)==[n-1 for n in initial]
            page.locator("#cancelGroup").select_option(group_a)
            page.locator("#cancelDraft").click()
            expect(page.get_by_test_id("receipt")).to_contain_text("MIXED_SIMULATED")
            expect(page.locator("#cancelGroup option")).to_have_count(2)
            assert stocks(a)==[initial[0],initial[1]-1]
            page.reload()
            expect(page.locator("#identity")).to_contain_text("test-buyer-a")
            page.locator("#orders").click()
            page.locator("#orderSelect").select_option(order["order_id"])
            page.locator("#orderDetail").click()
            expect(page.locator("#cancelGroup option")).to_have_count(2)
            page.locator("#cancelGroup").select_option(group_b)
            page.locator("#cancelDraft").click()
            expect(page.get_by_test_id("receipt")).to_contain_text('"state": "CANCELLED"')
            expect(page.locator("#cancelGroup option")).to_have_count(1)
            assert stocks(a)==initial
            browser.close()
    finally:
        server.should_exit=True;thread.join(5);sock.close()
