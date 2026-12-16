"""Delta16: H00-authorized existing bulk/filter behaviors; synthetic isolated fixtures."""
import os
import socket
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, update
from harness import make_app, offers, FIX
from test_buyer import app, login, cart, post, PREFIX
from test_review_delta03 import fetch
from test_review_delta04 import edit

IDS = ["test-offer-a", "test-offer-b", "test-offer-c"]

def third_offer(app):
    item = {**FIX["offers"][0], "offer_id": IDS[2], "name": "Producto ficticio C"}
    with app.state.ports["h02.uow"]() as s:
        s.execute(insert(offers).values(id=IDS[2], data=item))

def inventory(c):
    return {i: c.get(PREFIX+"/catalog/"+i).json() for i in IDS}

def three_lines(c):
    x = cart(c, 2)
    for i in IDS[1:]:
        x = edit(c, x, "add", offer_id=i, qty=1, offer_revision=1)
    return x

def test_bulk_two_selected_rollback_replay_and_restart(app):
    third_offer(app)
    a, b = login(app), login(app, "test-buyer-b")
    x = three_lines(a)
    y = cart(a, 1)
    foreign = cart(b, 1)
    baseline = inventory(a)
    path = "/carts/"+x["id"]+"/edit"
    body = {"op":"move","expected_revision":x["revision"],"target_id":y["id"],
            "target_revision":y["revision"],"offer_ids":IDS[:2],"confirm":True}
    post(a,path,{**body,"confirm":False},status=422)
    post(a,path,{**body,"offer_ids":[IDS[0],"missing"]},status=422)
    post(a,path,{**body,"target_id":foreign["id"],"target_revision":foreign["revision"]},status=404)
    post(a,path,{**body,"target_revision":y["revision"]-1},status=409)
    assert fetch(a,x)==x and fetch(a,y)==y and fetch(b,foreign)==foreign
    # Source validation after target save must roll back both writes.
    with app.state.ports["h02.uow"]() as s:
        old = dict(s.execute(select(offers.c.data).where(offers.c.id==IDS[2])).scalar_one())
        s.execute(update(offers).where(offers.c.id==IDS[2]).values(data={**old,"revision":2}))
    post(a,path,body,"bulk-two",409)
    assert fetch(a,x)==x and fetch(a,y)==y
    with app.state.ports["h02.uow"]() as s:
        s.execute(update(offers).where(offers.c.id==IDS[2]).values(data=old))
    result = post(a,path,body,"bulk-two")
    src,dst = result["source"],result["target"]
    assert src["lines"] == [x["lines"][2]]
    assert {l["offer_id"]:l["qty"] for l in dst["lines"]} == {IDS[0]:3,IDS[1]:1}
    assert src["revision"]==x["revision"]+1 and dst["revision"]==y["revision"]+1
    assert src["history"][-1]["lines"]==x["lines"] and dst["history"][-1]["lines"]==y["lines"]
    assert post(a,path,body,"bulk-two")==result
    assert fetch(a,x)==src and fetch(a,y)==dst and fetch(b,foreign)==foreign
    assert inventory(a)==baseline
    url=str(app.state.engine.url)
    app.state.engine.dispose()
    restarted=make_app(url)
    assert fetch(login(restarted),x)==src and fetch(login(restarted),y)==dst
    assert fetch(login(restarted,"test-buyer-b"),foreign)==foreign
    assert inventory(login(restarted))==baseline

def test_existing_cart_filters_owner_only_and_restart(app):
    a,b=login(app),login(app,"test-buyer-b")
    open_cart=edit(a,cart(a,1),"info",name="Privado abierto",notes="nota sintética propia")
    archived=edit(a,cart(a,1),"archive",confirm=True)
    deleted=edit(a,cart(a,1),"delete",confirm=True)
    foreign=edit(b,cart(b,1),"info",name="Ajeno único",notes="nota sintética ajena")
    def ids(c,state):
        r=c.get(PREFIX+"/carts",params={"state":state})
        assert r.status_code==200
        assert "nota sintética ajena" not in r.text if c is a else True
        return {x["id"] for x in r.json()}
    for state,expected in {"ALL":{open_cart["id"],archived["id"]},
                           "PRIVATE":{open_cart["id"]},
                           "PUBLIC":set(),"ARCHIVED":{archived["id"]}}.items():
        assert ids(a,state)==expected
    assert ids(b,"ALL")=={foreign["id"]}
    assert ids(b,"PRIVATE")=={foreign["id"]}
    assert ids(b,"ARCHIVED")==ids(b,"PUBLIC")==set()
    assert b.get(PREFIX+"/carts/"+open_cart["id"]).status_code==404
    assert a.get(PREFIX+"/carts/"+foreign["id"]).status_code==404
    assert TestClient(app).get(PREFIX+"/carts").status_code==401
    assert deleted["id"] not in ids(a,"ALL")
    url=str(app.state.engine.url)
    app.state.engine.dispose()
    restarted=make_app(url)
    a=login(restarted); b=login(restarted,"test-buyer-b")
    assert ids(a,"ALL")=={open_cart["id"],archived["id"]}
    assert ids(a,"PUBLIC")==set() and ids(a,"ARCHIVED")=={archived["id"]}
    assert ids(b,"ALL")=={foreign["id"]}

@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
def test_bulk_two_and_existing_filters_real_http(app):
    from playwright.sync_api import sync_playwright, expect
    import uvicorn
    third_offer(app)
    a,b=login(app),login(app,"test-buyer-b")
    x=edit(a,three_lines(a),"info",name="Origen múltiple")
    y=post(a,"/carts",{"name":"Destino múltiple"})
    z=edit(a,post(a,"/carts",{"name":"Archivo focal"}),"archive",confirm=True)
    foreign=post(b,"/carts",{"name":"Ajeno único"})
    baseline=inventory(a)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.listen()
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
    try:
        for _ in range(100):
            if server.started: break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_context().new_page()
            page.on("dialog",lambda d:d.accept())
            base=f"http://127.0.0.1:{port}/"
            page.goto(base);page.get_by_test_id("login").click()
            picker=page.get_by_test_id("cart-select")
            expect(picker.locator("option")).to_have_count(3)
            picker.select_option(x["id"])
            expect(page.locator("#cart h3")).to_contain_text("Origen múltiple")
            for i in IDS[:2]:
                page.locator(f'#cart input[data-offer="{i}"]').check()
            expect(page.locator("#cart input[data-offer]:checked")).to_have_count(2)
            expect(page.locator(f'#cart input[data-offer="{IDS[2]}"]')).not_to_be_checked()
            page.locator("#target").select_option(y["id"])
            page.locator("#move").click()
            expect(page.locator("#cart h3")).to_contain_text("Destino múltiple")
            expect(page.locator("#cart input[data-offer]")).to_have_count(2)
            page.reload()
            expect(page.locator("#cart h3")).to_contain_text("Destino múltiple")
            expect(page.locator("#cart input[data-offer]")).to_have_count(2)
            picker.select_option(x["id"])
            expect(page.locator("#cart h3")).to_contain_text("Origen múltiple")
            expect(page.locator("#cart input[data-offer]")).to_have_count(1)
            expect(page.locator(f'#cart input[data-offer="{IDS[2]}"]')).to_be_visible()
            for state,expected in [("ARCHIVED",{z["id"]}),("PUBLIC",set()),
                                   ("PRIVATE",{x["id"],y["id"]}),("ALL",{x["id"],y["id"],z["id"]})]:
                page.locator("#cartFilter").select_option(state)
                expect(picker.locator("option")).to_have_count(len(expected))
                assert set(picker.locator("option").evaluate_all("(xs)=>xs.map(x=>x.value)"))==expected
            second=browser.new_context().new_page()
            second.goto(base);second.locator("#who").select_option("test-buyer-b")
            second.get_by_test_id("login").click()
            expect(second.get_by_test_id("cart-select").locator("option")).to_have_count(1)
            expect(second.get_by_test_id("cart-select")).to_have_value(foreign["id"])
            assert [l["offer_id"] for l in fetch(a,x)["lines"]]==[IDS[2]]
            assert {l["offer_id"]:l["qty"] for l in fetch(a,y)["lines"]}=={IDS[0]:2,IDS[1]:1}
            assert fetch(b,foreign)==foreign and inventory(a)==baseline
            browser.close()
    finally:
        server.should_exit=True;thread.join(5);sock.close()


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
@pytest.mark.parametrize("initial_is_target",[False,True],ids=["different-cart","same-cart"])
def test_cart_load_generation_forced_out_of_order(app,initial_is_target):
    _run_cart_load_generation(app,initial_is_target)


class _IntentionalHeldRouteFailure(Exception):
    pass


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
def test_cart_load_held_route_abort_on_failure(app):
    with pytest.raises(_IntentionalHeldRouteFailure,match="before fulfill"):
        _run_cart_load_generation(app,False,fail_before_fulfill=True)


def _run_cart_load_generation(app,initial_is_target,*,fail_before_fulfill=False):
    """Hold the actual first GET response until newer selection and checks are visible."""
    from playwright.sync_api import sync_playwright, expect
    import json
    import uvicorn
    third_offer(app)
    a=login(app)
    x=edit(a,three_lines(a),"info",name="Origen carrera")
    y=post(a,"/carts",{"name":"Destino carrera"})
    initial=x if initial_is_target else y
    baseline=inventory(a)
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.listen()
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
    failure_started=None
    aborted=False
    try:
        for _ in range(100):
            if server.started: break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            pending=[]
            try:
                page=browser.new_context().new_page()
                page.set_default_timeout(8000)
                page.add_init_script("sessionStorage.setItem('h02-active:test-buyer-a',"+json.dumps(initial["id"])+")")
                held=[]
                def intercept(route):
                    if route.request.method=="GET" and not held:
                        pending.append(route)
                        response=route.fetch(timeout=8000)
                        assert response.status==200
                        assert response.json()["id"]==initial["id"]
                        held.append((route,response))
                    else:
                        route.continue_()
                page.route("**"+PREFIX+"/carts/"+initial["id"],intercept)
                page.goto(f"http://127.0.0.1:{port}/")
                page.get_by_test_id("login").click()
                picker=page.get_by_test_id("cart-select")
                expect(picker.locator("option")).to_have_count(2)
                expect(picker).to_have_value(initial["id"])
                # Pump the event loop until the first real HTTP response is held.
                # This is an event condition, not a delay chosen to hide the race.
                with page.expect_event("console",predicate=lambda m:m.text.startswith("H02 cart applied "),timeout=8000):
                    if initial_is_target:
                        page.locator("#reload").click()
                    else:
                        picker.select_option(x["id"])
                assert len(held)==1
                expect(page.locator("#cart h3")).to_have_text("Origen carrera · OPEN")
                for i in IDS[:2]:
                    page.locator(f'#cart input[data-offer="{i}"]').check()
                expect(page.locator("#cart input[data-offer]:checked")).to_have_count(2)
                if fail_before_fulfill:
                    failure_started=time.monotonic()
                    raise _IntentionalHeldRouteFailure("before fulfill")
                # Release unchanged old response after the latest load and selection.
                with page.expect_event("console",predicate=lambda m:m.text.startswith("H02 cart stale ") and m.text.endswith(initial["id"]),timeout=8000):
                    route,response=held[0]
                    route.fulfill(response=response)
                    pending.remove(route)
                expect(picker).to_have_value(x["id"])
                expect(page.locator("#cart h3")).to_have_text("Origen carrera · OPEN")
                expect(page.locator("#cart input[data-offer]:checked")).to_have_count(2)
                for i in IDS[:2]:
                    expect(page.locator(f'#cart input[data-offer="{i}"]')).to_be_checked()
                expect(page.locator(f'#cart input[data-offer="{IDS[2]}"]')).not_to_be_checked()
                assert page.evaluate("sessionStorage.getItem('h02-active:test-buyer-a')")==x["id"]
                assert fetch(a,x)==x and fetch(a,y)==y and inventory(a)==baseline
            finally:
                try:
                    for route in pending:
                        route.abort()
                        aborted=True
                finally:
                    browser.close()
    finally:
        server.should_exit=True
        try:
            thread.join(5)
        finally:
            sock.close()
        if failure_started is not None:
            assert aborted, "retained route must be explicitly aborted"
            assert not thread.is_alive(), "fixture server must terminate"
            assert time.monotonic()-failure_started < 10, "failure teardown exceeded 10s"
