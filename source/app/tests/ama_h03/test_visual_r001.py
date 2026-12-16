"""Visual-only fixture acceptance. Local HTTP and disposable SQLite only."""
import json
import socket
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright, expect
from ama_h03.harness import make_app

def test_visual_market_editor_and_mobile(tmp_path):
    app=make_app(f"sqlite:///{tmp_path/'visual.db'}")
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline:time.sleep(.05)
    assert server.started
    base=f"http://127.0.0.1:{port}/h03/"
    evidence=Path("h03-visual-evidence");evidence.mkdir(exist_ok=True)
    errors=[];external=[]
    def attach(page):
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.on("request",lambda r:external.append(r.url) if not r.url.startswith(base.rsplit("/h03/",1)[0]+"/") else None)
    def click(page,selector,expected):
        page.locator("#output").evaluate("(e)=>e.textContent=''")
        page.locator(selector).click()
        expect(page.locator("#output")).to_contain_text(expected)
        return json.loads(page.locator("#output").inner_text())
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            owner=browser.new_context(viewport={"width":1440,"height":1000}).new_page();attach(owner)
            owner.goto(base)
            expect(owner.locator("#examples .card")).to_have_count(3)
            expect(owner.locator("#examples button")).to_have_count(0)
            owner.locator("#category").select_option("Papelería")
            expect(owner.locator("#examples .card")).to_have_count(1)
            owner.locator("#category").select_option("all")
            owner.locator("#publicaciones").screenshot(path=str(evidence/"01-market-desktop.png"))
            owner.locator("#consent").check()
            draft=click(owner,"#draft","PRIVATE")
            click(owner,"#preview","preview_token")
            expect(owner.locator("#preview-card .card")).to_have_count(1)
            owner.locator("#story").fill("Lectura ficticia")
            expect(owner.locator("#publish")).to_be_disabled()
            click(owner,"#draft","PRIVATE")
            click(owner,"#preview","preview_token")
            expect(owner.locator("#preview-card")).to_contain_text("Lectura ficticia")
            owner.locator("#editor").screenshot(path=str(evidence/"02-editor.png"))
            click(owner,"#publish","PUBLISHED_TEST")
            click(owner,"#own","PUBLISHED_TEST")
            expect(owner.locator("#owner-cards")).to_contain_text("Deseo de ejemplo")
            payer=browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True).new_page();attach(payer)
            payer.goto(base)
            payer.locator("#actor").select_option("test-buyer-b")
            click(payer,"#list","Deseo de ejemplo")
            expect(payer.locator("#results .card")).to_have_count(1)
            payer.locator("#results button").click()
            expect(payer.locator("#detail-card")).to_contain_text("Lectura ficticia")
            expect(payer.locator("#detail-card")).to_contain_text("no verificada")
            assert payer.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            payer.locator('[data-amount="2500"]').click()
            expect(payer.locator("#amount")).to_have_value("2500")
            assert click(payer,"#review","PENDING")["amount_minor"]==2500
            expect(payer.locator("#contribution-status")).to_contain_text("No liquidada")
            payer.locator("#ficha").screenshot(path=str(evidence/"03-mobile-pending.png"))
            assert click(payer,"#pay","NOT_VERIFIED")["state"]=="CONFIRMED"
            expect(payer.locator("#contribution-status")).to_contain_text("exclusivamente simulada")
            click(payer,"#detail","confirmed_minor")
            expect(payer.locator("#detail-card")).to_contain_text("confirmado simulado")
            click(payer,"#receipt","SIMULATED_ONLY")
            payer.locator("#ficha").screenshot(path=str(evidence/"04-mobile-confirmed-simulation.png"))
            assert not errors,errors
            assert not external,external
            browser.close()
    finally:
        server.should_exit=True;thread.join(10);app.state.engine.dispose()
