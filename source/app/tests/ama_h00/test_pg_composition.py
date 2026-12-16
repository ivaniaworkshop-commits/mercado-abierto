"""Disposable PG service; one scenario, no production or exhaustive interleaving claim."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from h00_smoke_app import make_smoke_app
from test_composed_checkout import sign, head, new_cart, ok, P, A
from rio_pey_codi import ama_h01 as h01

@pytest.mark.skipif(os.environ.get("H00_PG_TEST") != "1", reason="explicit disposable PG service only")
def test_inverted_offer_order_concurrent_checkouts():
    app, mail, close = make_smoke_app(enable_checkout=True, pg_test=True)
    try:
        with TestClient(app, base_url="https://testserver") as a, TestClient(app, base_url="https://testserver") as b:
            sa, sb = sign(a,mail,"h00-pg-a"),sign(b,mail,"h00-pg-b")
            def prepare(c, s, names):
                cart = new_cart(c,s)
                catalog = {x["offer_id"]:x for x in ok(c.get(P+"/catalog"))["items"]}
                for name in names:
                    cart = ok(c.post(P+"/carts/"+cart["id"]+"/edit",json={"op":"add","offer_id":name,"qty":2,"offer_revision":catalog[name]["revision"],"expected_revision":cart["revision"]},headers=head(s)))
                q = ok(c.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(s)))
                assert q["total_minor"]==43100
                assert [x["offer_id"] for x in cart["lines"]]==names
                return {"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":43100}
            qa = prepare(a,sa,["test-offer-a","test-offer-b"])
            qb = prepare(b,sb,["test-offer-b","test-offer-a"])
            ready=Barrier(2)
            def confirm(c,s,q):
                ready.wait(timeout=5)
                return c.post(P+"/checkout/confirm",json=q,headers=head(s))
            with ThreadPoolExecutor(max_workers=2) as pool:
                fa=pool.submit(confirm,a,sa,qa)
                fb=pool.submit(confirm,b,sb,qb)
                ra,rb=fa.result(timeout=25),fb.result(timeout=25)
            assert sorted([ra.status_code,rb.status_code])==[200,409],(ra.text,rb.text)
            win,lose=(a,b) if ra.status_code==200 else (b,a)
            assert len(ok(win.get(A+"/orders"))["items"])==1
            assert ok(lose.get(A+"/orders"))["items"]==[]
            with app.state.h00_test_sessions() as db:
                rows={x["offer_id"]:x for x in db.execute(select(h01.offers)).mappings()}
                assert (rows["test-offer-a"]["stock"],rows["test-offer-b"]["stock"])==(3,1)
                assert all(x["held"]==0 for x in rows.values())
                assert len(db.execute(select(h01.reservations).where(h01.reservations.c.state=="CONSUMED")).all())==1
    finally:
        close()
