"""Separate browser contexts and actual HTTP, real isolated DB; no providers."""
import os, subprocess, sys, time, tempfile, socket
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from urllib.request import urlopen
def start(db,port):
    env=dict(os.environ,AMA_H01_TEST_ONLY="1",AMA_H01_DB=db)
    p=subprocess.Popen([sys.executable,"-m","uvicorn","harness:factory","--factory","--host","127.0.0.1","--port",str(port)],env=env,cwd=Path(__file__).parent)
    for _ in range(100):
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/ama/v1/seller/catalog",timeout=1):return p
        except OSError: time.sleep(.1)
    p.terminate();raise RuntimeError("server startup")
def stop(p):p.terminate();p.wait(timeout=15)
with tempfile.TemporaryDirectory() as tmp:
    db="sqlite:///"+tmp+"/f2e.db"
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    url=f"http://127.0.0.1:{port}/api/ama/v1/seller"
    p=start(db,port)
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch()
            a=b.new_context(extra_http_headers={"X-AMA-Test-Principal":"test-seller-a"});guest=b.new_context();other=b.new_context(extra_http_headers={"X-AMA-Test-Principal":"test-seller-b"});buyer=b.new_context(extra_http_headers={"X-AMA-Test-Principal":"test-buyer-a"})
            page=a.new_page();g=guest.new_page();bp=buyer.new_page()
            for ctx in (a,guest,other,buyer): ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url) else r.abort())
            page.goto(url+"/ui");page.locator("#store button").click();expect(page.locator("#notice")).to_have_text("Tienda guardada")
            page.locator("#reports").click();expect(page.locator("#report")).to_contain_text("test-order-a")
            expect(page.locator("#report")).to_contain_text('"draft_value_minor": 25100')
            expect(page.locator("#report")).to_contain_text("NOT_VERIFIED")
            expect(page.locator("#report")).not_to_contain_text("owner_id")
            for name,val in {"name":"F2E ficticio","description":"Descripción de prueba","sku":"F2E","price":"125.50","stock":"5"}.items():page.locator("#offer [name="+name+"]").fill(val)
            page.get_by_test_id("save-offer").click();expect(page.locator("#notice")).to_have_text("Producto guardado")
            g.goto(url+"/ui");expect(g.locator("#public")).to_contain_text("F2E ficticio")
            expect(g.locator("#public img")).to_be_visible();assert g.locator("#public img").evaluate("(img) => img.complete && img.naturalWidth === 96")
            bp.goto(url+"/ui");expect(bp.locator("#public")).to_contain_text("F2E ficticio")
            for unauthorized,code in ((g,401),(bp,403)):
                unauthorized.locator("#reports").click();expect(unauthorized.locator("#notice")).to_have_text("HTTP "+str(code));expect(unauthorized.locator("#report")).to_be_empty()
            op=other.new_page();op.goto(url+"/ui");op.locator("#reports").click();expect(op.locator("#notice")).to_have_text("HTTP 403");expect(op.locator("#report")).to_be_empty()
            item=a.request.get(url+"/catalog").json()["items"][0]
            page.get_by_role("button",name="Editar F2E ficticio").click();page.locator("#offer [name=stock]").fill("8");page.get_by_test_id("save-offer").click();expect(page.locator("#notice")).to_have_text("Producto guardado")
            g.reload();expect(g.locator("#public")).to_contain_text("8 pieza")
            data={"name":"F2E ficticio","description":"Descripción de prueba","sku":"F2E","category":"Juguetes","unit":"pieza","price_minor":12550,"stock":8,"published":True,"image_ref":"fixture-raster","expected_revision":2}
            assert other.request.put(url+"/offers/"+item["offer_id"],data=data,headers={"Idempotency-Key":"deny"}).status==403
            stop(p);p=start(db,port)
            page.reload();page.locator("#mine").click();expect(page.locator("#items")).to_contain_text("8 pieza")
            expect(page.locator("#store [name=name]")).to_have_value("Tienda ficticia A")
            page.locator("#store [name=name]").fill("Ficha F2E actualizada");page.locator("#store button").click();expect(page.locator("#notice")).to_have_text("Tienda guardada")
            assert g.request.get(url+"/stores/test-merchant-a").json()["revision"]==2
            page.reload();page.locator("#mine").click();expect(page.locator("#store [name=name]")).to_have_value("Ficha F2E actualizada")
            page.locator("#reports").click();expect(page.locator("#report")).to_contain_text('"draft_value_minor": 25100')
            page.get_by_role("button",name="Editar F2E ficticio").click();page.locator("#offer [name=published]").uncheck();page.get_by_test_id("save-offer").click();expect(page.locator("#notice")).to_have_text("Producto guardado")
            g.reload();expect(g.locator("#public")).not_to_contain_text("F2E ficticio")
            assert g.request.get(url+"/catalog/"+item["offer_id"]).status==404
            print("H01 F2E PASS: create/edit/public guest+buyer/cross-owner/restart/withdrawal/store-info/orders/cash-denials",flush=True)
            b.close()
    finally:stop(p)
