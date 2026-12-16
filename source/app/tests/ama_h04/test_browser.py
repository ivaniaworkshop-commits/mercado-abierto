import json
from datetime import datetime,timezone
import threading
import time
import socket
from playwright.sync_api import sync_playwright, expect
import uvicorn
from .harness import make_app

def test_browser_vertical(tmp_path):
    now=[datetime(2026,12,15,tzinfo=timezone.utc)]
    app,engine,_=make_app("sqlite:///"+str(tmp_path/"browser.sqlite"),now)
    sock=socket.socket();sock.bind(("127.0.0.1",0));sock.listen(128)
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
    try:
        for i in range(200):
            if server.started: break
            time.sleep(.025)
        assert server.started
        with sync_playwright() as p:
            browser=p.chromium.launch()
            def page(user):
                ctx=browser.new_context(extra_http_headers={"X-Test-Principal":user,"X-Test-CSRF":"fixture"})
                pg=ctx.new_page();pg.goto("http://127.0.0.1:"+str(port));return pg
            def click(pg,name):
                pg.get_by_test_id(name).click()
                expect(pg.get_by_test_id("status")).to_have_text("OK")
            def data(pg):
                return json.loads(pg.get_by_test_id("detail").inner_text())
            buyer=page("test-buyer-a");click(buyer,"create");rid=data(buyer)["rfq_id"];click(buyer,"publish")
            a=page("test-seller-a");click(a,"browse");a.locator("#listing button").filter(has_text=rid).click();expect(a.get_by_test_id("detail")).to_contain_text(rid);click(a,"offer")
            b=page("test-seller-b");b.get_by_test_id("rid").fill(rid);click(b,"load")
            b.get_by_test_id("merchant").fill("test-merchant-b")
            b.get_by_test_id("lines").fill(json.dumps([{"requested_product_id":"test-requested-a","offer_id":"test-offer-b","expected_revision":1,"qty":2,"unit":"paquete","price_minor":9000}]))
            click(b,"offer")
            click(buyer,"load");expect(buyer.get_by_test_id("comparison")).to_contain_text("25100")
            expect(buyer.get_by_test_id("comparison")).to_contain_text("18000")
            buyer.get_by_test_id("choose-test-merchant-a").click();buyer.get_by_test_id("confirm").check();click(buyer,"accept")
            assert data(buyer)["state"]=="AWARDED"
            buyer.reload();buyer.get_by_test_id("rid").fill(rid);click(buyer,"load")
            assert [x["state"] for x in data(buyer)["offers"]]==["ACCEPTED","NOT_AWARDED"]
            click(buyer,"fulfillment");assert data(buyer)["order"]["state"]=="DRAFT"
            other=page("test-buyer-b");other.get_by_test_id("rid").fill(rid);click(other,"load");other.get_by_test_id("cancel").click()
            expect(other.get_by_test_id("status")).to_contain_text("403")
            # Additional owner lifecycle, list visibility and exact deadline boundary.
            buyer.get_by_test_id("deadline").fill("2027-01-01T00:00:00Z")
            click(buyer,"create");second=data(buyer)["rfq_id"]
            buyer.get_by_test_id("requested").fill(json.dumps([{"requested_product_id":"test-requested-a","qty":3,"spec":"Revisión ficticia","unit":None}]))
            click(buyer,"edit");assert data(buyer)["lines"][0]["qty"]==3
            assert data(buyer)["request_revision"]==2
            click(buyer,"publish")
            click(buyer,"mine");expect(buyer.locator("#listing")).to_contain_text(second+" · OPEN")
            click(a,"browse");expect(a.locator("#listing")).to_contain_text(second+" · OPEN")
            now[0]=datetime(2027,1,1,tzinfo=timezone.utc)
            click(a,"browse");expect(a.locator("#listing")).not_to_contain_text(second)
            click(buyer,"mine");expect(buyer.locator("#listing")).to_contain_text(second+" · EXPIRED")
            click(buyer,"load");assert data(buyer)["state"]=="EXPIRED"
            click(buyer,"cancel");assert data(buyer)["state"]=="CANCELLED"
            click(buyer,"mine");expect(buyer.locator("#listing")).to_contain_text(second+" · CANCELLED")
            browser.close()
    finally:
        server.should_exit=True;thread.join(10);sock.close();engine.dispose()
