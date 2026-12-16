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


def test_browser_excess_and_moderation(tmp_path):
    app=make_app(f"sqlite:///{tmp_path/'policy-browser.db'}")
    sock=socket.socket();sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline:time.sleep(.05)
    assert server.started
    def click(page,selector,expected):
        page.locator("#output").evaluate("(e)=>e.textContent=''")
        page.locator(selector).click()
        expect(page.locator("#output")).to_contain_text(expected)
        return json.loads(page.locator("#output").inner_text())
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            url=f"http://127.0.0.1:{port}/h03/"
            own=browser.new_context().new_page();own.goto(url);own.locator("#consent").check()
            draft=click(own,"#draft","PRIVATE")
            click(own,"#preview","preview_token");click(own,"#publish","PUBLISHED_TEST")
            payer=browser.new_context().new_page();payer.goto(url);payer.locator("#actor").select_option("test-buyer-b")
            payer.locator("#wish").fill(draft["wish_id"]);click(payer,"#detail","PUBLISHED_TEST")
            review=click(payer,"#review","PENDING")
            click(payer,"#pay","NOT_VERIFIED")
            ops=browser.new_context().new_page();ops.goto(url);ops.locator("#actor").select_option("test-operator")
            ops.locator("#wish").fill(draft["wish_id"]);click(ops,"#detail","PUBLISHED_TEST")
            ops.locator("#origin").fill(review["contribution_id"])
            case=click(ops,"#observe-excess","unapplied_minor")
            click(payer,"#detail","unapplied_minor")
            payer.locator("#case").fill(case["case_id"])
            payer.locator("#target").select_option("test-offer-b")
            payer.locator("#excess-consent").check()
            result=click(payer,"#review-excess","RETURN_REQUESTED")
            assert result["review"]["execution"]=="HOLD"
            a=click(own,"#reconcile","R005A.DELTA06")
            assert a["funding"]["unapplied_minor"]==500
            assert a["funding"]["confirmed_minor"]==1000
            report=click(payer,"#report","case_id")
            click(ops,"#detail","PUBLISHED_TEST")
            ops.locator("#case").fill(report["case_id"])
            click(ops,"#moderate","WITHDRAW")
            click(payer,"#detail","404")
            browser.close()
        with app.state.factory() as s:
            assert len(s.execute(select(ledger)).all())==3
    finally:
        server.should_exit=True;thread.join(10);app.state.engine.dispose()

def test_browser_remediation_queue(tmp_path):
    from sqlalchemy import update
    from rio_pey_codi.ama_h03 import publications, remediation
    app=make_app(f"sqlite:///{tmp_path/'remediation-browser.db'}")
    sock=socket.socket();sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline:time.sleep(.05)
    assert server.started
    def click(page,selector,expected):
        page.locator("#output").evaluate("(e)=>e.textContent=''")
        page.locator(selector).click()
        expect(page.locator("#output")).to_contain_text(expected)
        return json.loads(page.locator("#output").inner_text())
    secret="Texto sintetico no revisado para cola"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            url=f"http://127.0.0.1:{port}/h03/"
            own=browser.new_context().new_page();own.goto(url);own.locator("#consent").check()
            d=click(own,"#draft","PRIVATE")
            click(own,"#preview","preview_token")
            published=click(own,"#publish","PUBLISHED_TEST")
            with app.state.factory.begin() as s:
                old=s.execute(select(publications).where(publications.c.id==published["publication_id"])).mappings().one()
                s.execute(update(publications).where(publications.c.id==old["id"]).values(snapshot={**old["snapshot"],"story":secret}))
            guest=browser.new_context().new_page();guest.goto(url);guest.locator("#actor").select_option("")
            expect(guest.locator("#remediation-panel")).to_be_hidden()
            assert click(guest,"#list",'"items": []')["items"]==[]
            ops=browser.new_context().new_page();ops.goto(url);ops.locator("#actor").select_option("test-operator")
            assert click(ops,"#remediation-scan",'"created": 1')["created"]==1
            q=click(ops,"#remediation-queue","OPEN")
            assert q["items"][0]["wish_revision"]==published["revision"]
            assert secret not in json.dumps(q)
            ops.locator("#remediation-items button").click()
            reviewed=click(ops,"#remediation-review","REVIEWED")
            ops.locator("#actor").select_option("")
            expect(ops.locator("#remediation-items button")).to_have_count(0)
            own.reload()
            own.locator("#wish").fill(d["wish_id"])
            q=click(own,"#remediation-own","REVIEWED")
            assert q["items"][0]["wish_revision"]==reviewed["revision"]
            own.locator("#remediation-items button").click()
            expect(own.locator("#remediation-revalidate")).to_be_disabled()
            own.locator("#story").fill("Proyecto de lectura de ejemplo")
            own.locator("#consent").check()
            corrected=click(own,"#draft","PUBLISHED_TEST")
            q=click(own,"#remediation-own","CORRECTED")
            assert q["items"][0]["wish_revision"]==corrected["revision"]
            own.locator("#remediation-items button").click()
            click(own,"#remediation-revalidate","RESOLVED")
            expect(own.locator("#publish")).to_be_disabled()
            assert click(guest,"#list",'"items": []')["items"]==[]
            click(own,"#preview","preview_token")
            click(own,"#publish","PUBLISHED_TEST")
            assert len(click(guest,"#list","Deseo de ejemplo")["items"])==1
            browser.close()
        with app.state.factory() as s:
            assert s.execute(select(remediation.c.state)).scalar_one()=="RESOLVED"
            assert len(s.execute(select(publications)).all())==2
            assert s.execute(select(ledger)).all()==[]
    finally:
        server.should_exit=True;thread.join(10);app.state.engine.dispose()


def test_browser_session_mode_authority_and_csrf(tmp_path):
    from rio_pey_codi.ama_h03 import wishes
    app=make_app(f"sqlite:///{tmp_path/'session-browser.db'}",ui_mode="session")
    sock=socket.socket();sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline:time.sleep(.05)
    assert server.started
    base=f"http://127.0.0.1:{port}"
    def session(browser, role_id):
        sid,(principal,csrf)=next((k,v) for k,v in app.state.session_tokens.items() if v[0]["user_id"]==role_id)
        context=browser.new_context()
        context.add_cookies([{"name":"h03_fixture_session","value":sid,"url":base,"httpOnly":True,"sameSite":"Strict"}])
        return context,csrf
    def click(page,selector,expected):
        page.locator("#output").evaluate("(e)=>e.textContent=''")
        page.locator(selector).click()
        expect(page.locator("#output")).to_contain_text(expected)
        return json.loads(page.locator("#output").inner_text())
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            guest=browser.new_context()
            g=guest.new_page();g.goto(base+"/h03/")
            expect(g.locator("#session-status")).to_contain_text("Invitado")
            expect(g.locator("#actor")).to_be_hidden()
            expect(g.locator("#remediation-panel")).to_be_hidden()
            assert click(g,"#list",'"items": []')["items"]==[]
            fake={"X-H03-Test-Actor":"test-operator","X-H03-Test-CSRF":"test-only"}
            assert guest.request.post(base+"/api/ama/v1/wish/ops/remediation/scan",headers=fake,data={}).status==401
            owner,csrf=session(browser,"test-buyer-a")
            page=owner.new_page()
            requests=[]
            page.on("request",lambda r:requests.append(r.all_headers()) if "/api/ama/v1/wish/" in r.url and r.method=="POST" else None)
            page.goto(base+"/h03/")
            expect(page.locator("#session-status")).to_contain_text("BUYER")
            expect(page.locator("#actor")).to_be_hidden()
            expect(page.locator("#remediation-owner")).to_be_visible()
            expect(page.locator("#remediation-ops")).to_be_hidden()
            page.locator("#actor").evaluate("(e)=>{e.value='test-operator';e.dispatchEvent(new Event('change'))}")
            expect(page.locator("#remediation-ops")).to_be_hidden()
            page.locator("#consent").check()
            page.locator('meta[name="csrf-token"]').evaluate("(e)=>e.remove()")
            click(page,"#draft","403 csrf_token_required")
            assert requests==[]
            assert owner.request.post(base+"/api/ama/v1/wish/ops/remediation/scan",headers=fake,data={}).status==403
            assert owner.request.post(base+"/api/ama/v1/wish/ops/remediation/scan",headers={**fake,"X-CSRF-Token":csrf},data={}).status==403
            page.reload();expect(page.locator("#session-status")).to_contain_text("BUYER")
            page.locator("#consent").check()
            draft=click(page,"#draft","PRIVATE")
            assert len(requests)==1
            assert requests[0]["x-csrf-token"]==csrf
            assert "x-h03-test-actor" not in requests[0] and "x-h03-test-csrf" not in requests[0]
            page.reload();expect(page.locator("#session-status")).to_contain_text("BUYER")
            assert click(page,"#own",draft["wish_id"])["items"][0]["wish_id"]==draft["wish_id"]
            operator,_=session(browser,"test-operator")
            ops=operator.new_page();ops.goto(base+"/h03/")
            expect(ops.locator("#session-status")).to_contain_text("OPERATOR")
            expect(ops.locator("#remediation-ops")).to_be_visible()
            expect(ops.locator("#remediation-owner")).to_be_hidden()
            assert click(ops,"#remediation-scan",'"created": 0')["created"]==0
            browser.close()
        with app.state.factory() as db:
            rows=db.execute(select(wishes)).mappings().all()
            assert len(rows)==1 and rows[0]["owner_id"]=="test-buyer-a"
            assert db.execute(select(ledger)).all()==[]
    finally:
        server.should_exit=True;thread.join(10);app.state.engine.dispose()
