#!/usr/bin/env python3
"""Render the public Mercado Abierto UI from an immutable source commit.

The only synthetic service is GET /v1/auth/me, which returns a disposable
visual-test identity. No real user, production backend, payments, or secrets.
"""
from __future__ import annotations
import hashlib, json, sys, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

MAIN_SHA = "ac6fc896e072aae2d86439c88d10fa06a2655288"
EXPECTED = {
    "static/unificada/mercado/index.html": "572d9512aaa299561dc3d200a6b6b1fc9e77a710",
    "static/unificada/mercado/styles.css": "8441e0a43e1657a756dd1be74f1d61a7a5102dc9",
    "static/unificada/mercado/data.js": "7c588b124344b60e400f5f637d44a4031a90660b",
    "static/unificada/mercado/app.js": "d983e3aebd8cf6cf919f2c99b19e50e61af4d5b2",
    "static/session-guard.js": "93427bfef921cd41d9b02a27a99c2d8d0275e690",
    "static/brand/ama-brand.js": "233833fd79efb5b0bb404c5244aeb32e5779d902",
    "static/brand/ama-brand.css": "1a6897aa0c1cba47d7b37b82b95e627aa34d5f28",
    "static/unificada/unificada.css": "46c13f3fe372ae99adf4ca95ea791165b7d0b6f6",
    "static/session-guard.css": "e107a01b66d3c511c459fb0a333321a530267ee2",
    "static/rio-help.css": "96fbae14acca08c5cf76e3f709c74738698b77e6",
    "static/rio-help.js": "3cafc961ab0d7382c9e06b93bf6d9f72019855ba",
    "static/unificada/puente.js": "e895fb2bf53aad6b121c1f515bbda5852890839c",
    "static/unificada/offline-manifiesto.js": "a4388ad4933b015f486d131e82f19905a0416ee4",
    "static/unificada/offline.js": "0c65a25e86c51d24440e74fd3f17a40523ad6158",
}
def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def main():
    source = Path(sys.argv[1]).resolve()
    app_root = source / "source" / "app" / "rio_pey_codi"
    static_root = app_root / "static"
    if not static_root.is_dir():
        raise SystemExit(f"static root missing: {static_root}")
    git_head = __import__("subprocess").check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if git_head != MAIN_SHA:
        raise SystemExit(f"wrong source HEAD: {git_head}")
    blob_readback = {}
    for rel, expected in EXPECTED.items():
        path = app_root / rel
        data = path.read_bytes()
        actual = git_blob_sha(data)
        if actual != expected:
            raise SystemExit(f"blob mismatch {rel}: {actual} != {expected}")
        blob_readback[rel] = {"git_blob_sha1": actual, "bytes": len(data)}

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/v1/auth/me":
                payload = json.dumps({
                    "id": "r048c-visual-fixture",
                    "fixture": "SYNTHETIC_LOCAL_ONLY",
                    "email": "visual-only@example.invalid",
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if path == "/healthz":
                payload = b'{"status":"LOCAL_RENDER_ONLY"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            return super().do_GET()
        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 8765), partial(Handler, directory=str(app_root)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.25)
    out = Path("out/r048c")
    out.mkdir(parents=True, exist_ok=True)
    console_errors, page_errors, bad_responses, external_requests = [], [], [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1050},
            device_scale_factor=1,
            service_workers="block",
        )
        page = context.new_page()
        def restrict_network(route):
            url = route.request.url
            if url.startswith("http://127.0.0.1:8765/"):
                route.continue_()
            else:
                external_requests.append(url)
                route.abort()
        page.route("**/*", restrict_network)
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("response", lambda res: bad_responses.append(
            {"url": res.url, "status": res.status}
        ) if res.status >= 400 else None)
        response = page.goto(
            "http://127.0.0.1:8765/static/unificada/mercado/index.html",
            wait_until="networkidle",
            timeout=45000,
        )
        page.wait_for_function(
            "document.documentElement.dataset.sessionReady === 'true'",
            timeout=15000,
        )
        page.wait_for_selector("#suppliers tbody tr", timeout=15000)
        page.wait_for_selector("#basket tbody tr", timeout=15000)
        page.locator("#run-mc").click()
        page.wait_for_selector("#monte-chart .bar-head", timeout=15000)
        checks = page.evaluate("""() => ({
          title: document.title,
          session_required: document.documentElement.dataset.sessionRequired === 'true',
          session_ready: document.documentElement.dataset.sessionReady === 'true',
          ama_surface: document.documentElement.dataset.amaSurface || null,
          data_class: globalThis.RIO_BOOTSTRAP?.scenario?.data_class || null,
          engine_ready: typeof globalThis.RIO_ENGINE?.calc === 'function',
          supplier_rows: document.querySelectorAll('#suppliers tbody tr').length,
          basket_rows: document.querySelectorAll('#basket tbody tr').length,
          creative_cards: document.querySelectorAll('#creative-results .candidate').length,
          guard_rows: document.querySelectorAll('#guard-list .guard-item').length,
          monte_carlo_bars: document.querySelectorAll('#monte-chart .bar-head').length,
          main_verdict: document.querySelector('#main-verdict')?.textContent || null,
          real_transaction_authorized: globalThis.RIO_ENGINE?.calc()?.real_transaction_authorized ?? null
        })""")
        if not (
            checks["title"] == "Mercado Abierto · Simulador R003"
            and checks["session_required"] and checks["session_ready"]
            and checks["data_class"] == "SYNTHETIC_ONLY"
            and checks["engine_ready"]
            and checks["supplier_rows"] == 3 and checks["basket_rows"] == 10
            and checks["creative_cards"] == 7 and checks["guard_rows"] == 7
            and checks["monte_carlo_bars"] == 4
            and checks["main_verdict"] == "HOLD"
            and checks["real_transaction_authorized"] is False
        ):
            raise SystemExit("UI contract failed: " + json.dumps(checks, ensure_ascii=False))
        page.screenshot(path=str(out / "mercado-abierto-main-ac6fc896-desktop.png"), full_page=True)
        desktop_size = page.evaluate("({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})")
        mobile = context.new_page()
        mobile.set_viewport_size({"width": 390, "height": 844})
        mobile.route("**/*", restrict_network)
        mobile.goto("http://127.0.0.1:8765/static/unificada/mercado/index.html", wait_until="networkidle", timeout=45000)
        mobile.wait_for_function("document.documentElement.dataset.sessionReady === 'true'", timeout=15000)
        mobile.wait_for_selector("#basket tbody tr", timeout=15000)
        mobile.locator("#run-mc").click()
        mobile.wait_for_selector("#monte-chart .bar-head", timeout=15000)
        mobile.screenshot(path=str(out / "mercado-abierto-main-ac6fc896-mobile.png"), full_page=True)
        mobile_size = mobile.evaluate("({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})")
        mobile.close()
        browser.close()
    screenshots = {}
    for path in sorted(out.glob("*.png")):
        data = path.read_bytes()
        screenshots[path.name] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }
    report = {
        "schema": "RIO_R048C_AUTHENTIC_UI_CAPTURE/1.0",
        "source": {
            "repository": "ivaniaworkshop-commits/mercado-abierto",
            "branch": "main",
            "commit": MAIN_SHA,
            "source_path": "source/app/rio_pey_codi/static/unificada/mercado/",
            "render_type": "LOCAL_BROWSER_RENDER_FROM_EXACT_GIT_COMMIT",
        },
        "capture": {
            "page": "/static/unificada/mercado/index.html",
            "title": "Mercado Abierto · Simulador R003",
            "desktop_viewport": {"width": 1440, "height": 1050},
            "desktop_document": desktop_size,
            "mobile_viewport": {"width": 390, "height": 844},
            "mobile_document": mobile_size,
            "response_status": response.status,
            "screenshots": screenshots,
        },
        "session": {
            "mode": "SYNTHETIC_LOCAL_VISUAL_FIXTURE",
            "identity": "r048c-visual-fixture",
            "endpoint": "GET /v1/auth/me",
            "production_session": False,
            "real_user_data": False,
        },
        "runtime": {
            "backend": "static files served locally; only /v1/auth/me and /healthz are fixture endpoints",
            "external_network_requests": external_requests,
            "http_errors": bad_responses,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "data_class": checks["data_class"],
            "real_transaction_authorized": checks["real_transaction_authorized"],
            "checks": checks,
        },
        "source_blobs": blob_readback,
        "safety": {
            "preproduction": "HOLD",
            "gif_generated": False,
            "mp4_generated": False,
            "deployment": False,
            "merge": False,
            "main_modified": False,
        },
    }
    (out / "RIO_R048C_UI_CAPTURE_PROVENANCE.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    server.shutdown()
    print(json.dumps(report, ensure_ascii=False, indent=2))
if __name__ == "__main__":
    main()
