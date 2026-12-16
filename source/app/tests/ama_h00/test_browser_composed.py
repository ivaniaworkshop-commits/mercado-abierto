"""Actual Chromium DOM actions across H05/H02/H04; localhost only, no request substitution."""
from contextlib import contextmanager
import json
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
import uvicorn
from playwright.sync_api import sync_playwright, expect
from sqlalchemy import insert, update, select
from h00_smoke_app import make_smoke_app
from rio_pey_codi import ama_h01 as h01

@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning",lifespan="off"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            deadline=time.monotonic()+15
            while not server.started:
                if not thread.is_alive() or time.monotonic()>deadline:
                    raise RuntimeError("local fixture server not ready")
                time.sleep(.05)
            yield "http://127.0.0.1:"+str(port)
        finally:
            server.should_exit=True
            thread.join(15)
            assert not thread.is_alive()

def form(page,identifier,fields):
    f=page.locator("#"+identifier)
    for key,value in fields.items():
        field=f.locator("[name="+key+"]")
        if field.evaluate("(e)=>e.tagName")=="SELECT": field.select_option(value)
        else: field.fill(value)
    f.locator("button").first.click()

def onboard(page,base,mail,email):
    page.goto(base+"/ama/h05/")
    expect(page.locator("#status")).to_have_text("Inicia sesión para consultar tu cuenta")
    form(page,"signup",{"email":email,"password":"fixture-only-passphrase","business_name":"Negocio ficticio"})
    expect(page.locator("#status")).to_have_text("VERIFICATION_REQUIRED")
    token=next(x["token"] for x in mail.outbox if x["email"]==email and x["kind"]=="verify")
    form(page,"verify",{"token":token})
    expect(page.locator("#status")).to_have_text("Cuenta autenticada")
    return json.loads(page.locator("#result").inner_text())

def click_wait(page,selector,path,status=200,method="POST"):
    with page.expect_response(lambda r:r.url.split("?")[0].endswith(path) and r.request.method==method) as resp:
        page.locator(selector).click()
    result=resp.value
    assert result.status==status,(path,result.status,result.text())
    return result.json()

def browser_guard(page,base):
    assert page.url.startswith(base+"/")
    expect(page.locator('meta[name="csrf-token"]')).to_have_count(1)
    assert page.locator('meta[name="csrf-token"]').get_attribute("content")

def grant_seller(app,profile):
    merchant=profile["memberships"][0]["id"]
    user=profile["user_id"]
    with app.state.h00_test_sessions.begin() as db:
        db.execute(insert(h01.stores).values(merchant_id=merchant,owner_id=user,name="Tienda ficticia",description="",revision=1))
        db.execute(update(h01.offers).where(h01.offers.c.offer_id=="test-offer-a").values(merchant_id=merchant))
    app.state.h00_test_grants[user]={"seller_merchant_ids":[merchant]}
    return merchant

def test_browser_account_cart_checkout_and_cancel():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with serve(app) as base, sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            ca,cb=browser.new_context(),browser.new_context()
            a,b=ca.new_page(),cb.new_page()
            onboard(a,base,mail,"browser-buyer@example.com")
            onboard(b,base,mail,"browser-other@example.com")
            a.goto(base+"/ama/h02/")
            browser_guard(a,base)
            expect(a.get_by_test_id("add-test-offer-a")).to_be_visible()
            a.locator("#cartName").fill("Carrito navegador")
            cart=click_wait(a,"#new","/buyer/carts")
            expect(a.locator("#cart")).to_contain_text("Carrito navegador")
            click_wait(a,'[data-testid="add-test-offer-a"]',"/carts/"+cart["id"]+"/edit")
            expect(a.locator("#cart")).to_contain_text("Producto ficticio A × 1")
            a.reload()
            expect(a.locator("#cart")).to_contain_text("Producto ficticio A × 1")
            a.locator("#mode").select_option("PICKUP")
            q=click_wait(a,"#quote","/checkout/quote")
            assert q["total_minor"]==12550
            expect(a.locator("#review")).to_contain_text("12550")
            a.locator("#accept").check()
            o=click_wait(a,"#confirm","/checkout/confirm")
            expect(a.locator("#receipt")).to_contain_text("CONFIRMED_SIMULATED")
            oid=o["order_id"]
            a.goto(base+"/ama/h05/")
            expect(a.locator("#status")).to_have_text("Cuenta autenticada")
            a.locator('[data-view="orders"]').click()
            expect(a.locator("#result")).to_contain_text(oid)
            b.locator('[data-view="orders"]').click()
            expect(b.locator("#result")).to_contain_text('"items": []')
            form(b,"order",{"identifier":oid})
            expect(b.locator("#status")).to_have_text("HTTP 404")
            a.goto(base+"/ama/h02/")
            listed=click_wait(a,"#orders","/buyer/orders",method="GET")
            assert [x["order_id"] for x in listed["items"]]==[oid]
            expect(a.locator("#orderSelect option")).to_have_count(1)
            a.locator("#orderSelect").select_option(oid)
            detail=click_wait(a,"#orderDetail","/buyer/orders/"+oid,method="GET")
            assert detail["order_id"]==oid and detail["state"]=="CONFIRMED_SIMULATED"
            expect(a.locator("#cancelGroup option")).to_have_count(2)
            assert json.loads(a.locator("#receipt").inner_text())==detail
            # Same authenticated browser, but deliberately invalid/missing CSRF.
            # No interception, no substituted responses, no payment authorization.
            denied=a.evaluate("""async () => {
                const r=await fetch('/api/ama/v1/buyer/checkout/pay',{
                    method:'POST',headers:{'Content-Type':'application/json',
                    'Idempotency-Key':crypto.randomUUID()},body:'{}'});
                return r.status;
            }""")
            assert denied==403
            click_wait(a,"#pay","/checkout/pay",503)
            expect(a.locator("#status")).to_have_text("simulation gate closed")
            assert json.loads(a.locator("#receipt").inner_text())==detail
            a.locator("#cancelGroup").select_option(o["groups"][0]["group_id"])
            a.once("dialog",lambda d:d.accept())
            cancel=click_wait(a,"#cancelDraft","/orders/"+oid+"/transition")
            assert cancel["state"]=="CANCELLED"
            expect(a.locator("#receipt")).to_contain_text("CANCELLED")
            a.goto(base+"/ama/h05/")
            expect(a.locator("#status")).to_have_text("Cuenta autenticada")
            form(a,"order",{"identifier":oid})
            expect(a.locator("#result")).to_contain_text("CANCELLED")
            with app.state.h00_test_sessions() as db:
                assert db.execute(select(h01.offers.c.stock).where(h01.offers.c.offer_id=="test-offer-a")).scalar_one()==5
                assert len(db.execute(select(h01.reversals)).all())==1
            a.locator("#logout").click()
            expect(a.locator("#status")).to_have_text("Sesión cerrada")
            a.goto(base+"/ama/h02/")
            expect(a.locator('meta[name="csrf-token"]')).to_have_count(0)
            ca.close();cb.close();browser.close()
    finally:
        close()

def test_browser_rfq_to_account_awarded_price():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with serve(app) as base, sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            ca,cb=browser.new_context(),browser.new_context()
            a,b=ca.new_page(),cb.new_page()
            onboard(a,base,mail,"rfq-browser-buyer@example.com")
            merchant=grant_seller(app,onboard(b,base,mail,"rfq-browser-seller@example.com"))
            a.goto(base+"/ama/h04/")
            browser_guard(a,base)
            now=datetime.now(timezone.utc)
            a.locator("#deadline").fill((now+timedelta(minutes=30)).isoformat())
            a.locator("#delivery").fill("PICKUP")
            req=click_wait(a,"#create","/api/ama/v1/rfq")
            rid=req["rfq_id"]
            expect(a.locator("#rid")).to_have_value(rid)
            click_wait(a,"#publish","/"+rid+"/publish")
            expect(a.locator("#detail")).to_contain_text("OPEN")
            b.goto(base+"/ama/h04/")
            browser_guard(b,base)
            b.locator("#rid").fill(rid)
            b.locator("#load").click()
            expect(b.locator("#detail")).to_contain_text(rid)
            b.locator("#merchant").fill(merchant)
            b.locator("#valid").fill((now+timedelta(minutes=15)).isoformat())
            b.locator("#lines").fill(json.dumps([{"requested_product_id":"test-requested-a","offer_id":"test-offer-a","expected_revision":1,"qty":2,"unit":"pieza","price_minor":8000}]))
            b.locator("#shipping").fill("500")
            click_wait(b,"#offer","/"+rid+"/offers")
            expect(b.locator("#comparison")).to_contain_text("16500")
            a.locator("#load").click()
            expect(a.locator("#comparison")).to_contain_text("16500")
            a.get_by_test_id("choose-"+merchant).click()
            a.locator("#confirm").check()
            award=click_wait(a,"#accept","/"+rid+"/accept")["award"]
            assert award["merchandise_total_minor"]==16000
            expect(a.locator("#detail")).to_contain_text("V2_SNAPSHOT_MATCH")
            a.goto(base+"/ama/h05/")
            expect(a.locator("#status")).to_have_text("Cuenta autenticada")
            form(a,"order",{"identifier":award["order_id"]})
            expect(a.locator("#result")).to_contain_text('"price_minor": 8000')
            expect(a.locator("#result")).to_contain_text('"state": "DRAFT"')
            ca.close();cb.close();browser.close()
    finally:
        close()
