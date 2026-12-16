import os
import socket
import threading
import time
import pytest
from harness import make_app

@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER")!="1",reason="requires installed Chromium")
def test_browser_real_http(tmp_path,monkeypatch):
    from playwright.sync_api import sync_playwright, expect
    import uvicorn
    monkeypatch.setenv("AMA_H02_FIXTURE","1")
    app=make_app("sqlite:///"+str(tmp_path/"browser.db"))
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
            a=browser.new_context();b=browser.new_context()
            page=a.new_page();page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_test_id("search").fill("Producto")
            page.get_by_test_id("find").click()
            page.get_by_test_id("add-test-offer-a").click()
            page.get_by_test_id("login").click()
            expect(page.locator("#cart")).to_contain_text("Producto ficticio A")
            page.locator("#mode").select_option("PICKUP");page.get_by_test_id("quote").click()
            expect(page.locator("#review")).to_contain_text("12550")
            page.locator("#accept").check();page.get_by_test_id("confirm").click()
            expect(page.get_by_test_id("receipt")).to_contain_text("CONFIRMED_SIMULATED")
            page.get_by_test_id("pay").click()
            expect(page.get_by_test_id("receipt")).to_contain_text("NOT_VERIFIED")
            page.reload();expect(page.locator("#identity")).to_contain_text("test-buyer-a")
            page.locator("#orders").click();expect(page.get_by_test_id("receipt")).to_contain_text("SIMULATED_ONLY")
            second=b.new_page();second.goto(f"http://127.0.0.1:{port}/")
            second.locator("#who").select_option("test-buyer-b");second.get_by_test_id("login").click()
            expect(second.locator("#identity")).to_contain_text("test-buyer-b")
            second.locator("#orders").click();expect(second.get_by_test_id("receipt")).to_contain_text('"items": []')
            browser.close()
    finally:
        server.should_exit=True;thread.join(5);sock.close()
