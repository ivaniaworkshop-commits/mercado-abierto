"""Actual HTTP browser → API → isolated database, independent browser contexts."""
import json
import socket
import threading
import time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from ama_h03.harness import make_app
from sqlalchemy import select
from rio_pey_codi.ama_h03 import ledger

def test_browser_vertical(tmp_path):
    app=make_app(f"sqlite:///{tmp_path/'browser.db'}")
    sock=socket.socket();sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline:time.sleep(.05)
    assert server.started
    def click(page,button,expect_text):
        page.get_by_test_id(button).click()
        expect(page.get_by_test_id("output")).to_contain_text(expect_text)
        return json.loads(page.get_by_test_id("output").inner_text())
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            own=browser.new_context().new_page();other=browser.new_context().new_page()
            url=f"http://127.0.0.1:{port}/h03/"
            own.goto(url);own.locator("#consent").check()
            d=click(own,"draft","PRIVATE")
            click(own,"preview","preview_token");click(own,"publish","PUBLISHED_TEST")
            other.goto(url);other.get_by_test_id("actor").select_option("test-buyer-b")
            click(other,"list","Deseo de ejemplo")
            other.get_by_test_id("wish").fill(d["wish_id"])
            click(other,"detail","25100")
            click(other,"review","PENDING");click(other,"pay","NOT_VERIFIED")
            click(other,"receipt","SIMULATED_ONLY")
            other.reload();other.get_by_test_id("actor").select_option("test-buyer-b")
            other.get_by_test_id("wish").fill(d["wish_id"])
            a=click(other,"detail","confirmed_minor")
            assert a["funding"]["confirmed_minor"]==1000
            own.reload();click(own,"own","confirmed_minor")
            click(own,"withdraw","PRIVATE")
            other.get_by_test_id("detail").click()
            expect(other.get_by_test_id("output")).to_contain_text("404")
            browser.close()
        with app.state.factory() as s:
            assert len(s.execute(select(ledger)).all())==2
    finally:
        server.should_exit=True;thread.join(10);app.state.engine.dispose()
