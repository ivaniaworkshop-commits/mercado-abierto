"""Focused regressions for the three NONE nodes in Claude review Delta02."""
import os
import socket
import threading
import time

import pytest
from sqlalchemy import select, update
from harness import make_app, offers
from test_buyer import app, login, cart, post, PREFIX


def fetch(c, x):
    r = c.get(PREFIX + "/carts/" + x["id"])
    assert r.status_code == 200
    return r.json()


def add_b(c, x):
    return post(c, "/carts/" + x["id"] + "/edit", {
        "op": "add", "offer_id": "test-offer-b", "qty": 1,
        "offer_revision": 1, "expected_revision": x["revision"]})


def stocks(c):
    return [c.get(PREFIX + "/catalog/" + oid).json()["stock_available"]
            for oid in ("test-offer-a", "test-offer-b")]


def test_remove_one_line_isolated_and_persistent(app):
    a, b = login(app), login(app, "test-buyer-b")
    x = add_b(a, cart(a, 2))
    y = cart(a, 1, "test-offer-b")
    before = stocks(a)
    path = "/carts/" + x["id"] + "/edit"
    payload = {"op": "remove", "offer_id": "test-offer-a",
               "expected_revision": x["revision"]}
    post(b, path, payload, status=404)
    post(a, path, {**payload, "expected_revision": x["revision"] - 1}, status=409)
    post(a, path, {**payload, "offer_id": "missing"}, status=404)
    assert fetch(a, x) == x
    removed = post(a, path, payload, "remove-once")
    assert removed["revision"] == x["revision"] + 1
    assert removed["lines"] == [x["lines"][1]]
    assert removed["history"][-1]["lines"] == x["lines"]
    assert post(a, path, payload, "remove-once") == removed
    post(a, path, {**payload, "expected_revision": removed["revision"]}, status=404)
    assert fetch(a, y) == y
    assert stocks(a) == before
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    restarted = login(make_app(url))
    assert fetch(restarted, x) == removed
    assert fetch(restarted, y) == y
    assert stocks(restarted) == before


def test_move_subset_atomic_replay_and_restart(app):
    a, b = login(app), login(app, "test-buyer-b")
    x = add_b(a, cart(a, 2))
    y = cart(a, 1)
    foreign = cart(b, 1)
    before = stocks(a)
    path = "/carts/" + x["id"] + "/edit"
    payload = {"op": "move", "target_id": y["id"], "target_revision": y["revision"],
               "expected_revision": x["revision"], "offer_ids": ["test-offer-a"],
               "confirm": True}
    post(a, path, {**payload, "confirm": False}, status=422)
    post(a, path, {**payload, "target_id": foreign["id"], "target_revision": foreign["revision"]}, status=404)
    post(a, path, {**payload, "target_revision": y["revision"] - 1}, status=409)
    post(a, path, {**payload, "offer_ids": ["missing"]}, status=422)
    assert fetch(a, x) == x and fetch(a, y) == y and fetch(b, foreign) == foreign
    # Target save precedes source snapshot validation. A stale remaining
    # source line must roll back BOTH writes and the idempotency claim.
    with app.state.ports["h02.uow"]() as s:
        old = dict(s.execute(select(offers.c.data).where(offers.c.id == "test-offer-b")).scalar_one())
        s.execute(update(offers).where(offers.c.id == "test-offer-b").values(data={**old, "revision": 2}))
    post(a, path, payload, "move-once", 409)
    assert fetch(a, x) == x and fetch(a, y) == y
    with app.state.ports["h02.uow"]() as s:
        s.execute(update(offers).where(offers.c.id == "test-offer-b").values(data=old))
    moved = post(a, path, payload, "move-once")
    src, dst = moved["source"], moved["target"]
    assert src["lines"] == [x["lines"][1]]
    assert dst["lines"][0]["offer_id"] == "test-offer-a"
    assert dst["lines"][0]["qty"] == 3 and len(dst["lines"]) == 1
    assert src["revision"] == x["revision"] + 1
    assert dst["revision"] == y["revision"] + 1
    assert src["history"][-1]["lines"] == x["lines"]
    assert dst["history"][-1]["lines"] == y["lines"]
    assert post(a, path, payload, "move-once") == moved
    assert fetch(b, foreign) == foreign
    assert stocks(a) == before
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    restarted = login(make_app(url))
    assert fetch(restarted, x) == src and fetch(restarted, y) == dst
    assert stocks(restarted) == before


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER") != "1", reason="requires installed Chromium")
def test_select_move_remove_real_http(app):
    from playwright.sync_api import sync_playwright, expect
    import uvicorn

    a = login(app)
    x = add_b(a, cart(a, 1))
    x = post(a, "/carts/" + x["id"] + "/edit", {
        "op": "info", "name": "Origen focal", "expected_revision": x["revision"]})
    y = post(a, "/carts", {"name": "Destino focal"})
    before = stocks(a)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.listen()
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_test_id("login").click()
            heading = page.locator("#cart h3")
            expect(heading).to_be_visible()
            picker = page.get_by_test_id("cart-select")
            picker.select_option(y["id"])
            expect(heading).to_contain_text("Destino focal")
            expect(page.locator("#cart")).not_to_contain_text("Producto ficticio A")
            picker.select_option(x["id"])
            expect(heading).to_contain_text("Origen focal")
            expect(page.locator("#cart")).to_contain_text("Producto ficticio A")
            expect(page.locator("#cart")).to_contain_text("Producto ficticio B")
            page.locator('#cart input[data-offer="test-offer-a"]').check()
            page.locator("#target").select_option(y["id"])
            page.locator("#move").click()
            expect(heading).to_contain_text("Destino focal")
            expect(page.locator("#cart")).to_contain_text("Producto ficticio A")
            expect(page.locator("#cart")).not_to_contain_text("Producto ficticio B")
            picker.select_option(x["id"])
            expect(heading).to_contain_text("Origen focal")
            expect(page.locator("#cart")).not_to_contain_text("Producto ficticio A")
            expect(page.locator("#cart")).to_contain_text("Producto ficticio B")
            page.locator("#cart").get_by_role("button", name="Quitar", exact=True).click()
            expect(page.locator("#cart")).not_to_contain_text("Producto ficticio B")
            picker.select_option(y["id"])
            expect(heading).to_contain_text("Destino focal")
            page.reload()
            expect(heading).to_contain_text("Destino focal")
            expect(picker).to_have_value(y["id"])
            expect(page.locator("#cart")).to_contain_text("Producto ficticio A")
            second = browser.new_context().new_page()
            second.goto(f"http://127.0.0.1:{port}/")
            second.locator("#who").select_option("test-buyer-b")
            second.get_by_test_id("login").click()
            expect(second.locator("#identity")).to_contain_text("test-buyer-b")
            expect(second.get_by_test_id("status")).to_have_text("OK")
            expect(second.get_by_test_id("cart-select").locator("option")).to_have_count(0)
            assert fetch(a, x)["lines"] == []
            assert [l["offer_id"] for l in fetch(a, y)["lines"]] == ["test-offer-a"]
            assert stocks(a) == before
            browser.close()
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()
