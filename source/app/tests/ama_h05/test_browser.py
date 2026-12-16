import contextlib
import socket
import threading
import time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from harness import make_app

@contextlib.contextmanager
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
                    raise RuntimeError("Local server did not start")
                time.sleep(.05)
            yield "http://127.0.0.1:"+str(port)+"/ama/h05/"
        finally:
            server.should_exit=True
            thread.join(15)
            assert not thread.is_alive()

def form(page, identifier, fields):
    node=page.locator("#"+identifier)
    for key,value in fields.items():
        field=node.locator("[name="+key+"]")
        if field.evaluate("(e)=>e.tagName")== "SELECT":
            field.select_option(value)
        else:
            field.fill(value)
    node.locator("button").click()

def onboard(page, url, mail, email):
    page.goto(url)
    expect(page.get_by_test_id("status")).to_have_text("Inicia sesión para consultar tu cuenta")
    form(page,"signup",{"email":email,"password":"fixture-only-passphrase","business_name":"Negocio "+email[0]})
    expect(page.get_by_test_id("status")).to_have_text("VERIFICATION_REQUIRED")
    token=next(x["token"] for x in mail.outbox if x["email"]==email and x["kind"]=="verify")
    form(page,"verify",{"token":token})
    expect(page.get_by_test_id("status")).to_have_text("Cuenta autenticada")
    expect(page.get_by_test_id("result")).to_contain_text(email)

def test_two_browser_contexts_ui_api_db_restart(tmp_path):
    db=tmp_path/"browser.sqlite"
    app,sessions,mail,_,_=make_app(db)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        ca,cb=browser.new_context(),browser.new_context()
        a,b=ca.new_page(),cb.new_page()
        with serve(app) as url:
            onboard(a,url,mail,"a@example.com")
            onboard(b,url,mail,"b@example.com")
            form(a,"address",{"label":"Ficticia A","destination":"TEST-ZONA-A"})
            expect(a.get_by_test_id("status")).to_have_text("Dirección guardada")
            b.get_by_role("button",name="Direcciones",exact=True).click()
            expect(b.get_by_test_id("result")).to_contain_text('"items": []')
            form(b,"order",{"identifier":"test-order-a"})
            expect(b.get_by_test_id("status")).to_have_text("HTTP 404")
            form(a,"order",{"identifier":"test-order-a"})
            expect(a.get_by_test_id("result")).to_contain_text("test-order-a")
            form(a,"return",{"target":"CART","cart_id":"test-cart-a"})
            expect(a.get_by_test_id("result")).to_contain_text('"auto_execute": false')
            form(a,"support",{"category":"PRIVACY","message":"Prueba sintética"})
            expect(a.get_by_test_id("status")).to_have_text("Solicitud registrada")
            a.reload()
            expect(a.get_by_test_id("status")).to_have_text("Cuenta autenticada")
        sessions.kw["bind"].dispose()
        app2,sessions2,_,_,_=make_app(db)
        with serve(app2) as url2:
            a.goto(url2)
            expect(a.get_by_test_id("status")).to_have_text("Cuenta autenticada")
            a.get_by_role("button",name="Direcciones",exact=True).click()
            expect(a.get_by_test_id("result")).to_contain_text("TEST-ZONA-A")
            a.get_by_role("button",name="Mis solicitudes",exact=True).click()
            expect(a.get_by_test_id("result")).to_contain_text("OPEN_TEST")
            a.get_by_test_id("logout").click()
            expect(a.get_by_test_id("status")).to_have_text("Sesión cerrada")
            a.reload()
            expect(a.get_by_test_id("status")).to_have_text("Inicia sesión para consultar tu cuenta")
            b.goto(url2)
            expect(b.get_by_test_id("status")).to_have_text("Cuenta autenticada")
        sessions2.kw["bind"].dispose()
        ca.close();cb.close();browser.close()
