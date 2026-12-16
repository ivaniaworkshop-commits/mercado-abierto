"""Delta04: targeted partial-node assertions, isolated synthetic data only."""
import os
import socket
import threading
import time
import pytest
from fastapi.testclient import TestClient
from harness import make_app, FIX
from test_buyer import app, login, cart, post, PREFIX, confirm_body
from test_review_delta03 import fetch, add_b, stocks


def edit(c, x, op, key=None, status=200, **fields):
    return post(c, "/carts/" + x["id"] + "/edit",
                {"op": op, "expected_revision": x["revision"], **fields}, key, status)


def test_metadata_exact_budget_and_private_notes(app):
    a, b = login(app), login(app, "test-buyer-b")
    seller = login(app, "test-seller-a")
    x = cart(a, 1)
    y = cart(a, 1, "test-offer-b")
    before = stocks(a)
    fields = {"name": "Proyecto focal", "notes": "objetivo privado ficticio", "budget_minor": 1000000000}
    for invalid in [-1, 1000000001, 1.5, True, "12550", None]:
        edit(a, x, "info", status=422, **{**fields, "budget_minor": invalid})
    edit(a, x, "info", status=422, name=" ")
    edit(a, x, "info", status=422, notes="x" * 1001)
    edit(b, x, "info", status=404, **fields)
    edit(seller, x, "info", status=404, **fields)
    assert fetch(a, x) == x
    changed = edit(a, x, "info", key="metadata-once", **fields)
    assert all(changed[k] == v for k, v in fields.items())
    assert changed["revision"] == x["revision"] + 1
    assert changed["lines"] == x["lines"]
    assert changed["history"][-1]["name"] == x["name"]
    assert edit(a, x, "info", key="metadata-once", **fields) == changed
    edit(a, x, "info", status=409, **fields)
    zero = edit(a, changed, "info", budget_minor=0)
    assert zero["budget_minor"] == 0 and zero["notes"] == fields["notes"]
    exact = edit(a, zero, "info", budget_minor=12551)
    assert exact["budget_minor"] == 12551
    assert b.get(PREFIX + "/carts/" + x["id"]).status_code == 404
    assert seller.get(PREFIX + "/carts/" + x["id"]).status_code == 404
    assert fetch(a, y) == y and stocks(a) == before
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    restarted = login(make_app(url))
    assert fetch(restarted, x) == exact
    assert fetch(restarted, y) == y


def test_quantity_line_note_save_and_seller_projection(app):
    a, b = login(app), login(app, "test-buyer-b")
    x = add_b(a, cart(a, 1))
    before = stocks(a)
    increased = edit(a, x, "qty", offer_id="test-offer-a", qty=5)
    assert increased["lines"][0]["qty"] == 5
    edit(a, increased, "qty", status=409, offer_id="test-offer-a", qty=6)
    for invalid in [0, -1, 1.25, True, "2"]:
        edit(a, increased, "qty", status=422, offer_id="test-offer-a", qty=invalid)
    reduced = edit(a, increased, "qty", offer_id="test-offer-a", qty=2)
    assert reduced["lines"][0]["qty"] == 2
    note = "nota privada ficticia"
    edit(b, reduced, "line_note", status=404, offer_id="test-offer-a", note=note)
    edit(a, reduced, "line_note", status=422, offer_id="test-offer-a", note="x" * 501)
    noted = edit(a, reduced, "line_note", offer_id="test-offer-a", note=note)
    assert noted["lines"][0]["note"] == note
    # Client cannot authoritatively set price, merchant or product name through save.
    lines = [{**noted["lines"][0], "qty": 3, "price_minor": 1,
              "merchant_id": "fake-merchant", "name": "fake-name"}, noted["lines"][1]]
    edit(a, noted, "save", status=422, lines=[lines[0], lines[0]])
    edit(a, noted, "save", status=409, lines=[{**lines[0], "expected_revision": 2}])
    edit(b, noted, "save", status=404, lines=lines)
    assert fetch(a, noted) == noted
    saved = edit(a, noted, "save", key="save-once", lines=lines)
    assert saved["revision"] == noted["revision"] + 1
    assert saved["lines"][0] == {**noted["lines"][0], "qty": 3}
    assert saved["lines"][1] == noted["lines"][1]
    assert edit(a, noted, "save", key="save-once", lines=lines) == saved
    edit(a, noted, "save", status=409, lines=lines)
    assert stocks(a) == before
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    restarted = make_app(url)
    a = login(restarted)
    assert fetch(a, x) == saved
    q = post(a, "/checkout/quote", {"cart_id": saved["id"], "expected_revision": saved["revision"],
                                    "delivery_mode": "PICKUP", "synthetic_destination_id": "test-destination-a"})
    order = post(a, "/checkout/confirm", confirm_body(q))
    assert order["total_minor"] == 3 * 12550 + 9000
    assert order["lines"][0]["note"] == note
    s = login(restarted, "test-seller-a")
    projection = s.get(PREFIX + "/orders/" + order["order_id"]).json()
    assert len(projection["lines"]) == 1
    assert projection["lines"][0]["offer_id"] == "test-offer-a"
    assert "note" not in projection["lines"][0]
    assert note not in str(projection)
    assert note not in s.get(PREFIX + "/orders?scope=seller").text


def test_history_limit_sort_and_selected_clear(app):
    a = login(app)
    x = cart(a, 1, "test-offer-b")
    x = edit(a, x, "add", offer_id="test-offer-a", qty=1, offer_revision=1)
    before = stocks(a)
    assert [l["offer_id"] for l in x["lines"]] == ["test-offer-b", "test-offer-a"]
    for field in ["name", "merchant_id", "category"]:
        x = edit(a, x, "save", lines=list(reversed(sorted(x["lines"], key=lambda l: l[field]))))
        x = edit(a, x, "sort", field=field)
        assert x["lines"] == sorted(x["lines"], key=lambda l: l[field])
    edit(a, x, "sort", status=422, field="unknown")
    for i in range(33):
        x = edit(a, x, "info", name="Version " + str(i))
    assert len(x["history"]) == 30
    assert [v["name"] for v in x["history"]] == ["Version " + str(i) for i in range(2, 32)]
    edit(a, x, "restore", status=422, history_index=-1, confirm=True)
    edit(a, x, "restore", status=422, history_index=30, confirm=True)
    edit(a, x, "clear", status=422, offer_ids=["test-offer-a"], confirm=False)
    assert fetch(a, x) == x
    cleared = edit(a, x, "clear", offer_ids=["test-offer-a"], confirm=True)
    assert [l["offer_id"] for l in cleared["lines"]] == ["test-offer-b"]
    assert len(cleared["history"]) == 30
    assert cleared["history"][-1]["lines"] == x["lines"]
    restored = edit(a, cleared, "restore", history_index=29, confirm=True)
    assert restored["lines"] == x["lines"]
    assert restored["name"] == "Version 32"
    assert stocks(a) == before
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    assert fetch(login(make_app(url)), x) == restored


def test_catalog_projection_and_pagination(app):
    guest = TestClient(app)
    expected = FIX["offers"]
    first = guest.get(PREFIX + "/catalog", params={"limit": 1}).json()
    assert first["items"] == expected[:1] and first["next_cursor"] == expected[0]["offer_id"]
    second = guest.get(PREFIX + "/catalog", params={"limit": 1, "cursor": first["next_cursor"]}).json()
    assert second["items"] == expected[1:] and second["next_cursor"] is None
    for o in expected:
        r = guest.get(PREFIX + "/catalog", params={"q": o["name"], "category": o["category"]})
        assert r.status_code == 200 and r.json()["items"] == [o]
        assert guest.get(PREFIX + "/catalog/" + o["offer_id"]).json() == o
    assert guest.get(PREFIX + "/catalog", params={"q": "Producto ficticio A", "category": "Papelería"}).json()["items"] == []
    assert guest.get(PREFIX + "/catalog/missing").status_code == 404
    assert guest.get(PREFIX + "/catalog?limit=0").status_code == 422
    assert guest.get(PREFIX + "/catalog?limit=101").status_code == 422


def test_delivery_quote_modes_and_revalidation(app):
    a, b = login(app), login(app, "test-buyer-b")
    guest = TestClient(app)
    x = add_b(a, cart(a, 1))
    before = stocks(a)
    payload = {"cart_id": x["id"], "expected_revision": x["revision"],
               "delivery_mode": "DELIVERY", "synthetic_destination_id": "test-destination-b"}
    post(guest, "/checkout/quote", payload, status=401)
    post(b, "/checkout/quote", payload, status=404)
    for invalid in [{"delivery_mode": ""}, {"delivery_mode": "REAL"},
                    {"synthetic_destination_id": "unapproved-destination"}]:
        post(a, "/checkout/quote", {**payload, **invalid}, status=422)
    pickup = post(a, "/checkout/quote", {**payload, "delivery_mode": "PICKUP"})
    delivery = post(a, "/checkout/quote", payload)
    assert pickup["total_minor"] == 21550 and pickup["quote"]["cost_minor"] == 0
    assert delivery["total_minor"] == 26550 and delivery["quote"]["cost_minor"] == 5000
    assert delivery["quote"]["mode"] == "SIMULATED"
    assert delivery["synthetic_destination_id"] == "test-destination-b"
    assert delivery["quote"]["groups"] == ["test-merchant-a", "test-merchant-b"]
    original = app.state.ports["logistics.quote"]
    def changed(p, b, s):
        result = original(p, b, s)
        return {**result, "cost_minor": result["cost_minor"] + 1}
    app.state.ports["logistics.quote"] = changed
    post(a, "/checkout/confirm", confirm_body(delivery), "delivery-retry", 409)
    assert a.get(PREFIX + "/orders").json()["items"] == []
    assert fetch(a, x) == x and stocks(a) == before
    app.state.ports["logistics.quote"] = original
    result = post(a, "/checkout/confirm", confirm_body(delivery), "delivery-retry")
    assert result["total_minor"] == 26550
    assert result["payment"] == "NOT_ATTEMPTED"


@pytest.mark.skipif(os.getenv("AMA_H02_BROWSER") != "1", reason="requires installed Chromium")
def test_editor_metadata_quantity_notes_and_bulk_ui(app):
    from playwright.sync_api import sync_playwright, expect
    import uvicorn
    a = login(app)
    x = add_b(a, cart(a, 2))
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
            page = browser.new_context().new_page()
            page.on("dialog", lambda d: d.accept())
            page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_test_id("login").click()
            expect(page.locator("#cart")).to_contain_text("Producto ficticio A")
            page.locator("#cartName").fill("Carrito focal")
            page.locator("#notes").fill("objetivo sintético privado")
            page.locator("#budget").fill("12345")
            page.locator("#saveInfo").click()
            expect(page.locator("#cart h3")).to_contain_text("Carrito focal")
            row = page.locator("#cart > div").filter(has_text="Producto ficticio A")
            row.get_by_role("button", name="+", exact=True).click()
            expect(row).to_contain_text("× 3")
            row.get_by_role("button", name="−", exact=True).click()
            expect(row).to_contain_text("× 2")
            row.get_by_label("Cantidad de Producto ficticio A").fill("4")
            row.get_by_role("button", name="Cambiar cantidad").click()
            expect(row).to_contain_text("× 4")
            row.get_by_label("Nota de Producto ficticio A").fill("nota de línea ficticia")
            row.get_by_role("button", name="Guardar nota").click()
            # Readback through API disambiguates an input's unsaved DOM value.
            for _ in range(100):
                actual = fetch(a, x)
                if actual["lines"][0]["note"] == "nota de línea ficticia":
                    break
                time.sleep(.05)
            assert actual["lines"][0]["note"] == "nota de línea ficticia"
            page.reload()
            expect(page.locator("#cart h3")).to_contain_text("Carrito focal")
            expect(page.locator("#notes")).to_have_value("objetivo sintético privado")
            expect(page.locator("#budget")).to_have_value("12345")
            expect(row.get_by_label("Nota de Producto ficticio A")).to_have_value("nota de línea ficticia")
            expect(row).to_contain_text("× 4")
            page.locator('#cart input[data-offer="test-offer-a"]').check()
            page.locator("#clearSelected").click()
            expect(page.locator("#cart")).not_to_contain_text("Producto ficticio A")
            expect(page.locator("#cart")).to_contain_text("Producto ficticio B")
            actual = fetch(a, x)
            assert actual["name"] == "Carrito focal" and actual["budget_minor"] == 12345
            assert [l["offer_id"] for l in actual["lines"]] == ["test-offer-b"]
            assert stocks(a) == before
            browser.close()
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()
