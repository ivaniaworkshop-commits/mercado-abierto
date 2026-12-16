"""Lote C: ratified R020 semantics; no cross-module or real-provider changes."""
import os
import socket
import threading
import time
import pytest
from fastapi.testclient import TestClient
from harness import make_app
from test_buyer import app,login,cart,post,PREFIX
from test_review_delta03 import fetch,stocks
from test_review_delta04 import edit


def test_name_search_combined_with_state_and_owner(app):
    a,b=login(app),login(app,"test-buyer-b")
    x=edit(a,cart(a,1),"info",name="Compra Azul",notes="solo secreto")
    y=edit(a,cart(a,1),"info",name="Compra Azul archivo")
    y=edit(a,y,"archive",confirm=True)
    z=edit(a,cart(a,1),"info",name="Compra Verde")
    foreign=edit(b,cart(b,1),"info",name="Compra Azul ajena")
    def ids(client,state,q):
        r=client.get(PREFIX+"/carts",params={"state":state,"q":q})
        assert r.status_code==200
        return {row["id"] for row in r.json()}
    assert ids(a,"ALL"," AZUL ")=={x["id"],y["id"]}
    assert ids(a,"PRIVATE","azul")=={x["id"]}
    assert ids(a,"ARCHIVED","azul")=={y["id"]}
    assert ids(a,"PUBLIC","azul")==set()
    assert ids(a,"ALL","secreto")==set()
    assert ids(a,"ALL","verde")=={z["id"]}
    assert ids(b,"ALL","azul")=={foreign["id"]}
    assert TestClient(app).get(PREFIX+"/carts?q=azul").status_code==401
    assert a.get(PREFIX+"/carts",params={"q":"x"*121}).status_code==422


def test_explicit_destination_quantity_confirmation_replay_restart(app):
    a,b=login(app),login(app,"test-buyer-b")
    x=cart(a,1)
    y=post(a,"/carts",{"name":"Destino"})
    f=cart(b,1)
    archived=edit(a,cart(a,1),"archive",confirm=True)
    before=stocks(a)
    body={"op":"add","offer_id":"test-offer-a","qty":3,"offer_revision":1,
          "expected_revision":y["revision"],"explicit_destination":True,"confirm":True}
    path="/carts/"+y["id"]+"/edit"
    for invalid in [False,0,1.5,"2"]:
        post(a,path,{**body,"qty":invalid},status=422)
    post(a,path,{**body,"qty":6},status=409)
    post(a,path,{**body,"confirm":False},status=422)
    post(a,path,{**body,"expected_revision":y["revision"]+1},status=409)
    post(a,path,{**body,"offer_revision":2},status=409)
    post(b,path,body,status=404)
    post(a,"/carts/"+f["id"]+"/edit",{**body,"expected_revision":f["revision"]},status=404)
    post(a,"/carts/"+archived["id"]+"/edit",{**body,"expected_revision":archived["revision"]},status=409)
    assert fetch(a,x)==x and fetch(a,y)==y
    original=app.state.ports["wishes.obligations"]
    app.state.ports["wishes.obligations"]=lambda p,b,s:{"pending_minor":1,"confirmed_minor":0,"unapplied_minor":0,"has_open_case":False}
    try:
        post(a,path,body,"explicit-add",409)
        assert fetch(a,y)==y
    finally:
        app.state.ports["wishes.obligations"]=original
    result=post(a,path,body,"explicit-add")
    assert result["revision"]==y["revision"]+1
    assert len(result["lines"])==1 and result["lines"][0]["qty"]==3
    assert result["lines"][0]["price_minor"]==12550
    assert post(a,path,body,"explicit-add")==result
    post(a,path,{**body,"qty":2},"explicit-add",409)
    assert fetch(a,x)==x and fetch(b,f)==f and stocks(a)==before
    url=str(app.state.engine.url);app.state.engine.dispose()
    a2=login(make_app(url))
    assert fetch(a2,y)==result and fetch(a2,x)==x and stocks(a2)==before


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
def test_summary_search_and_explicit_destination_real_http(app):
    from playwright.sync_api import sync_playwright,expect
    import uvicorn
    a,b=login(app),login(app,"test-buyer-b")
    x=edit(a,cart(a,1),"info",name="Origen Azul")
    y=post(a,"/carts",{"name":"Destino Azul"})
    z=edit(a,post(a,"/carts",{"name":"Archivo Azul"}),"archive",confirm=True)
    foreign=post(b,"/carts",{"name":"Ajeno Azul"})
    before=stocks(a)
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
            page=browser.new_context().new_page();base=f"http://127.0.0.1:{port}/"
            page.goto(base)
            page.get_by_test_id("login").click()
            picker=page.get_by_test_id("cart-select")
            expect(picker.locator("option")).to_have_count(3)
            picker.select_option(x["id"])
            expect(page.locator("#cart h3")).to_contain_text("Origen Azul")
            expect(page.locator("#cartSummary")).to_have_text("Líneas: 1 · Unidades: 1 · Subtotal: 12550 centavos (sin entrega)")
            page.get_by_test_id("choose-test-offer-a").click()
            expect(page.locator("#addChoice")).to_be_visible()
            assert set(page.locator("#addTarget option").evaluate_all("(xs)=>xs.map(x=>x.value)"))=={x["id"],y["id"]}
            page.locator("#addTarget").select_option(y["id"])
            page.locator("#addQty").fill("0");page.locator("#addConfirm").click()
            expect(page.locator("#status")).to_have_text("Cantidad o destino inválido")
            assert fetch(a,y)==y
            page.locator("#addQty").fill("3");page.locator("#addCancel").click()
            expect(page.locator("#addChoice")).to_be_hidden()
            assert fetch(a,y)==y
            page.get_by_test_id("choose-test-offer-a").click()
            expect(page.locator("#addChoice")).to_be_visible()
            page.locator("#addTarget").select_option(y["id"]);page.locator("#addQty").fill("3")
            page.locator("#addConfirm").click()
            expect(page.locator("#addChoice")).to_be_hidden()
            expect(page.locator("#cart h3")).to_contain_text("Origen Azul")
            expect(page.locator("#cartSummary")).to_contain_text("Subtotal: 12550")
            assert fetch(a,x)==x and fetch(a,y)["lines"][0]["qty"]==3
            picker.select_option(y["id"])
            expect(page.locator("#cartSummary")).to_have_text("Líneas: 1 · Unidades: 3 · Subtotal: 37650 centavos (sin entrega)")
            page.reload()
            expect(picker).to_have_value(y["id"])
            expect(page.locator("#cartSummary")).to_contain_text("Subtotal: 37650")
            page.locator("#cartFilter").select_option("ARCHIVED")
            expect(page.locator("#cart h3")).to_contain_text("Archivo Azul")
            expect(page.locator("#cartSummary")).to_have_text("Líneas: 0 · Unidades: 0 · Subtotal: 0 centavos (sin entrega)")
            page.locator("#cartFilter").select_option("PRIVATE")
            expect(picker.locator("option")).to_have_count(2)
            page.locator("#cartSearch").fill("Destino");page.locator("#cartFind").click()
            expect(picker.locator("option")).to_have_count(1)
            expect(picker).to_have_value(y["id"])
            page.locator("#cartSearch").fill("Ajeno");page.locator("#cartFind").click()
            expect(picker.locator("option")).to_have_count(0)
            expect(page.locator("#cart h3")).to_have_count(0)
            expect(page.locator("#cartSummary")).to_contain_text("Subtotal: 0")
            assert stocks(a)==before and fetch(b,foreign)==foreign
            browser.close()
    finally:
        server.should_exit=True;thread.join(5);sock.close()
