#!/usr/bin/env python3
"""Capture the public signup/login UI from the immutable Mercado Abierto main commit.

Only GET /public-status and GET /v1/auth/me are local visual fixtures.
No account is created, no email is sent, and no production session is used.
"""
from __future__ import annotations
import hashlib, json, sys, time, subprocess
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

MAIN_SHA = "ac6fc896e072aae2d86439c88d10fa06a2655288"
EXPECTED = {
    "static/login.html": "4154d6cda5028eddc3126d1a032ea60001522fdc",
    "static/auth.js": "be198b75e0026fa20998385076ef9af276eeba0b",
    "static/owner-invite.js": "ae6e92762a7147c091edbdd5cc0c3cfe909beb94",
    "static/style.css": "c60cfd426eb8ccff859089ded7631a2a83447e00",
    "static/workspace.css": "0f5a0adcde0c8de10b508caa0fa75b00931593fd",
    "static/rio-help.css": "96fbae14acca08c5cf76e3f709c74738698b77e6",
    "static/rio-help.js": "3cafc961ab0d7382c9e06b93bf6d9f72019855ba",
    "static/brand/ama-brand.js": "233833fd79efb5b0bb404c5244aeb32e5779d902",
    "static/brand/ama-brand.css": "1a6897aa0c1cba47d7b37b82b95e627aa34d5f28",
    "static/brand/ama-favicon.webp": "53c86b5509ec0302fcefb2d01db88d2f328e04b9",
    "static/brand/ama-mascota-mono.webp": "1c2209ac5eef56b84ddaad31eea5aa5ac0c50477",
    "static/brand/ama-mascota-clasica.webp": "1404240e64da8f1c019fa747666a58bcb2004dd0",
}
def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def main():
    source = Path(sys.argv[1]).resolve()
    app_root = source / "source" / "app" / "rio_pey_codi"
    head = subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
    if head != MAIN_SHA:
        raise SystemExit(f"wrong source HEAD: {head}")
    source_blobs = {}
    for rel, expected in EXPECTED.items():
        data = (app_root / rel).read_bytes()
        actual = blob_sha(data)
        if actual != expected:
            raise SystemExit(f"blob mismatch {rel}: {actual} != {expected}")
        source_blobs[rel] = {"git_blob_sha1":actual,"bytes":len(data)}

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/public-status":
                # Deliberate fixture to expose the public registration UI.
                payload = json.dumps({
                    "access_enabled": True,
                    "registration_enabled": True,
                    "password_reset_enabled": False,
                    "verification_email_enabled": False,
                    "fixture": "SYNTHETIC_LOCAL_ONLY",
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Length",str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if path == "/v1/auth/me":
                # No authenticated identity exists for this public-page capture.
                payload = b"{}"
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Length",str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            return super().do_GET()
        def log_message(self,*_args): pass

    server = ThreadingHTTPServer(("127.0.0.1",8766),partial(Handler,directory=str(app_root)))
    Thread(target=server.serve_forever,daemon=True).start()
    time.sleep(0.2)
    out=Path("out/r048c");out.mkdir(parents=True,exist_ok=True)
    console_errors=[];page_errors=[];bad_responses=[];external=[]
    def restrict(route):
        url=route.request.url
        if url.startswith("http://127.0.0.1:8766/"): route.continue_()
        else: external.append(url);route.abort()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":1440,"height":1000},device_scale_factor=1,service_workers="block")
        page=context.new_page();page.route("**/*",restrict)
        page.on("console",lambda m:console_errors.append(m.text) if m.type=="error" else None)
        page.on("pageerror",lambda e:page_errors.append(str(e)))
        page.on("response",lambda r:bad_responses.append({"url":r.url,"status":r.status}) if r.status>=400 else None)
        response=page.goto("http://127.0.0.1:8766/static/login.html",wait_until="networkidle",timeout=45000)
        page.wait_for_function("document.getElementById('login-submit') && !document.getElementById('login-submit').disabled",timeout=15000)
        page.screenshot(path=str(out/"mercado-abierto-main-ac6fc896-login-desktop.png"),full_page=True)
        page.locator('[data-auth-open="signup"]').click()
        page.wait_for_function("document.querySelector('[data-auth-view=signup]').hidden === false",timeout=10000)
        page.wait_for_function("document.getElementById('signup-submit') && !document.getElementById('signup-submit').disabled",timeout=10000)
        page.screenshot(path=str(out/"mercado-abierto-main-ac6fc896-signup-desktop.png"),full_page=True)
        desktop={"width":1440,"height":1000,"document":page.evaluate("({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})")}
        mobile=browser.new_context(viewport={"width":390,"height":844},device_scale_factor=1,service_workers="block")
        mp=mobile.new_page();mp.route("**/*",restrict)
        mp.on("console",lambda m:console_errors.append(m.text) if m.type=="error" else None)
        mp.on("pageerror",lambda e:page_errors.append(str(e)))
        mp.on("response",lambda r:bad_responses.append({"url":r.url,"status":r.status}) if r.status>=400 else None)
        mp.goto("http://127.0.0.1:8766/static/login.html",wait_until="networkidle",timeout=45000)
        mp.wait_for_function("document.getElementById('login-submit') && !document.getElementById('login-submit').disabled",timeout=15000)
        mp.locator('[data-auth-open="signup"]').click()
        mp.wait_for_function("document.querySelector('[data-auth-view=signup]').hidden === false",timeout=10000)
        mp.wait_for_function("document.getElementById('signup-submit') && !document.getElementById('signup-submit').disabled",timeout=10000)
        mp.screenshot(path=str(out/"mercado-abierto-main-ac6fc896-signup-mobile.png"),full_page=True)
        mobile_info={"width":390,"height":844,"document":mp.evaluate("({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})")}
        mobile.close();context.close();browser.close()
    screenshots={}
    for path in sorted(out.glob("*login*.png"))+sorted(out.glob("*signup*.png")):
        b=path.read_bytes();screenshots[path.name]={"sha256":hashlib.sha256(b).hexdigest(),"bytes":len(b)}
    report={
      "schema":"RIO_R048C_PUBLIC_SIGNUP_UI_CAPTURE/1.0",
      "source":{"repository":"ivaniaworkshop-commits/mercado-abierto","branch":"main","commit":MAIN_SHA,"page":"/static/login.html","render_type":"LOCAL_BROWSER_RENDER_FROM_EXACT_GIT_COMMIT"},
      "capture":{"title":"Iniciar sesión · Mercado Abierto","desktop":desktop,"mobile":mobile_info,"login_response_status":response.status,"screenshots":screenshots},
      "fixtures":{"public_status":{"access_enabled":True,"registration_enabled":True,"password_reset_enabled":False,"verification_email_enabled":False,"synthetic":True},"session":{"mode":"UNAUTHENTICATED_PUBLIC_ENTRY","production_session":False,"real_user_data":False},"account_created":False,"email_sent":False},
      "runtime":{"external_network_requests":external,"http_errors":bad_responses,"console_errors":console_errors,"page_errors":page_errors},
      "source_blobs":source_blobs,
      "safety":{"preproduction":"HOLD","gif_generated":False,"mp4_generated":False,"deployment":False,"merge":False,"main_modified":False}
    }
    (out/"RIO_R048C_SIGNUP_UI_CAPTURE_PROVENANCE.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if external or bad_responses or console_errors or page_errors:
        raise SystemExit("browser diagnostics not clean: "+json.dumps(report,ensure_ascii=False))
    server.shutdown()
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
