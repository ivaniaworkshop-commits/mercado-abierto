"""Visual H04 acceptance: offline illustration + real composed AccountService/H04 on loopback only."""
import os
import re
import sys
from pathlib import Path
from html import escape
from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.routing import APIRoute
from playwright.sync_api import sync_playwright, expect
from sqlalchemy import insert, update

APP=Path(__file__).resolve().parents[2]
VISUAL=APP/"rio_pey_codi/static/ama/h04/visual.html"
sys.path.insert(0,str(APP/"tests/ama_h00"))
from h00_smoke_app import make_smoke_app
from test_browser_composed import serve, onboard
from rio_pey_codi import ama_h01 as h01

def snapshot(page,name):
    dest=Path(os.environ.get("H04_VISUAL_EVIDENCE","h04-visual-evidence"))
    dest.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(dest/name),full_page=True,timeout=10000)

def ok(page):
    expect(page.locator("#status")).to_contain_text("OK · respuesta del motor",timeout=10000)

def preview_ok(page):
    expect(page.locator("#status")).to_contain_text("operación ilustrativa",timeout=10000)

def tab(page,name):
    page.locator(f'[data-view="{name}"]').click()

def act(page,name):
    page.locator(f'[data-act="{name}"]').click()

def grant(app,profile,offer):
    merchant=profile["memberships"][0]["id"]
    user=profile["user_id"]
    with app.state.h00_test_sessions.begin() as db:
        db.execute(insert(h01.stores).values(merchant_id=merchant,owner_id=user,name="Proveedor ficticio",description="",revision=1))
        db.execute(update(h01.offers).where(h01.offers.c.offer_id==offer).values(merchant_id=merchant))
    app.state.h00_test_grants[user]={"seller_merchant_ids":[merchant]}
    return merchant

def mount_visual(app):
    # Reuse the already authorized H00 document renderer for the session-bound CSRF meta.
    # No change to production route, backend, grant semantics or worker bytes.
    original=next(r.endpoint for r in app.router.routes if isinstance(r,APIRoute) and r.name=="module_page")
    def view(request:Request):
        response=original("h04",request)
        rendered=response.body.decode()
        meta=re.search(r'<meta name="csrf-token" content="[^"]*">',rendered)
        source=VISUAL.read_text(encoding="utf-8")
        if meta:
            source=source.replace('<meta charset="utf-8">','<meta charset="utf-8">'+meta.group(0),1)
        return HTMLResponse(source,headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})
    app.router.routes.insert(0,APIRoute("/h04-visual-test",view,methods=["GET"],response_class=HTMLResponse))

def test_preview_comparison_and_mobile():
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            page=browser.new_page(viewport={"width":1440,"height":960})
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(VISUAL.as_uri())
            preview_ok(page)
            expect(page.locator("#mode")).to_have_text("Vista previa · datos ficticios")
            tab(page,"mine");preview_ok(page)
            page.locator('[data-open="demo-material-oficina"]').click();preview_ok(page)
            expect(page.locator(".offer-card")).to_have_count(2)
            expect(page.locator(".comparison")).to_contain_text("$6,190.00")
            expect(page.locator(".comparison")).to_contain_text("$6,150.00")
            snapshot(page,"comparison-desktop.png")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            snapshot(page,"comparison-mobile.png")
            page.locator("[data-choose]").first.click()
            act(page,"accept")
            expect(page.locator("#status")).to_contain_text("confirmación explícita")
            page.locator("#confirm").check();act(page,"accept");preview_ok(page)
            expect(page.locator("#view")).to_contain_text("Propuesta adjudicada")
            act(page,"fulfillment");preview_ok(page)
            expect(page.locator("#orderResult")).to_contain_text("DRAFT")
            assert not errors,errors
        finally:
            browser.close()

def test_visual_real_engine_two_suppliers():
    app,mail,close=make_smoke_app(enable_checkout=True)
    mount_visual(app)
    try:
        with serve(app) as base,sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                b=browser.new_context().new_page()
                a=browser.new_context().new_page()
                c=browser.new_context().new_page()
                onboard(b,base,mail,"visual-h04-buyer@example.com")
                pa=onboard(a,base,mail,"visual-h04-seller-a@example.com")
                pc=onboard(c,base,mail,"visual-h04-seller-b@example.com")
                ma=grant(app,pa,"test-offer-a")
                mc=grant(app,pc,"test-offer-b")
                for page in (b,a,c):
                    page.goto(base+"/h04-visual-test");ok(page)
                    expect(page.locator("#actor")).to_be_hidden()
                    expect(page.locator('meta[name="csrf-token"]')).to_have_count(1)
                tab(b,"new");ok(b)
                b.locator(".spec").fill("Artículo ficticio B2B")
                b.locator(".qty").fill("2")
                with b.expect_response(lambda r:r.url.endswith("/api/ama/v1/rfq") and r.request.method=="POST") as response:
                    act(b,"save")
                assert response.value.status==200
                rid=response.value.json()["rfq_id"];ok(b)
                act(b,"publish");ok(b)
                for page,offer,price,shipping,merchant in ((a,"test-offer-a","80.00","5.00",ma),(c,"test-offer-b","90.00","0.00",mc)):
                    tab(page,"seller");ok(page)
                    page.locator(f'[data-open="{rid}"]').click();ok(page)
                    expect(page.locator("#merchant")).to_have_value(merchant)
                    page.locator(".catalog-choice").select_option(offer)
                    page.locator(".negotiated").fill(price)
                    page.locator("#shipping").fill(shipping)
                    page.locator("#logistics").fill("Entrega sintética")
                    with page.expect_response(lambda r:r.url.endswith("/offers") and r.request.method=="POST") as response:
                        act(page,"offer")
                    assert response.value.status==200
                    ok(page)
                    expect(page.locator(".offer-card")).to_have_count(1)
                act(b,"reload");ok(b)
                expect(b.locator(".offer-card")).to_have_count(2)
                expect(b.locator(".comparison")).to_contain_text("$165.00")
                expect(b.locator(".comparison")).to_contain_text("$180.00")
                expect(b.locator(".comparison")).to_contain_text("$80.00")
                expect(b.locator("#offers")).to_contain_text("Unidades diferentes")
                b.locator(".offer-card").filter(has_text=ma).locator("[data-choose]").click()
                b.locator("#confirm").check()
                with b.expect_response(lambda r:r.url.endswith("/accept") and r.request.method=="POST") as response:
                    act(b,"accept")
                assert response.value.status==200
                award=response.value.json()["award"]
                assert award["merchandise_total_minor"]==16000
                assert award["logistics_minor"]==500
                assert award["total_minor"]==16500
                assert award["pricing_bridge"]=="V2_SNAPSHOT_MATCH"
                assert award["price_snapshot"]["lines"][0]["unit_price_minor"]==8000
                ok(b)
                expect(b.locator("#view")).to_contain_text("Propuesta adjudicada")
                snapshot(b,"award-engine.png")
                b.reload();ok(b);tab(b,"mine");ok(b)
                b.locator(f'[data-open="{rid}"]').click();ok(b)
                act(b,"fulfillment");ok(b)
                expect(b.locator("#orderResult")).to_contain_text(award["order_id"])
                expect(b.locator("#orderResult")).to_contain_text("DRAFT")
                # Seller cannot see competing offers, award or owner-private order.
                a.goto(base+"/h04-visual-test");ok(a)
                denial=a.request.get(base+"/api/ama/v1/rfq/"+rid+"/fulfillment")
                assert denial.status==403
            finally:
                browser.close()
    finally:
        close()
