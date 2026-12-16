"""Five-module V2 sandbox paths. Real worker ports; fake users, no payments."""
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import insert, update, select
from h00_smoke_app import make_smoke_app
from test_composed_checkout import sign,head,new_cart,add,stock,ok,P,A
from rio_pey_codi import ama_h01 as h01

R="/api/ama/v1/rfq"
W="/api/ama/v1/wish"

def seller_fixture(app, c, session):
    # Explicit synthetic commercial grant intersects actual account membership.
    profile=ok(c.get(A+"/profile"))
    merchant=profile["memberships"][0]["id"]
    user=profile["user_id"]
    with app.state.h00_test_sessions.begin() as s:
        s.execute(insert(h01.stores).values(merchant_id=merchant,owner_id=user,name="Tienda ficticia",description="",revision=1))
        s.execute(update(h01.offers).where(h01.offers.c.offer_id=="test-offer-a").values(merchant_id=merchant))
    app.state.h00_test_grants[user]={"seller_merchant_ids":[merchant]}
    assert merchant in ok(c.get(A+"/principal"))["merchant_ids"]
    return merchant

def test_rfq_award_price_and_account_readback():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-rfq-buyer"),sign(b,mail,"h00-rfq-seller")
            merchant=seller_fixture(app,b,sb)
            deadline=(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()
            valid=(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat()
            req=ok(a.post(R,json={"lines":[{"requested_product_id":"test-requested-a","qty":2,"spec":"Artículo ficticio","unit":"pieza"}],"deadline":deadline,"delivery_mode":"PICKUP"},headers=head(sa)))
            path=R+"/"+req["rfq_id"]
            published=ok(a.post(path+"/publish",json={"expected_revision":req["revision"]},headers=head(sa)))
            offered=ok(b.post(path+"/offers",json={"expected_revision":published["revision"],"merchant_id":merchant,"lines":[{"requested_product_id":"test-requested-a","offer_id":"test-offer-a","expected_revision":1,"qty":2,"unit":"pieza","price_minor":8000}],"lead_days":1,"valid_until":valid,"logistics":"Entrega ficticia","logistics_minor":500},headers=head(sb)))
            quote=offered["offers"][0]
            payload={"expected_revision":offered["revision"],"offer_id":quote["offer_id"],"offer_revision":quote["revision"],"confirmed":True}
            assert b.post(path+"/accept",json=payload,headers=head(sb)).status_code==403
            key=head(sa,"rfq-once")
            result=ok(a.post(path+"/accept",json=payload,headers=key))
            assert ok(a.post(path+"/accept",json=payload,headers=key))==result
            award=result["award"]
            assert award["merchandise_total_minor"]==16000 and award["logistics_minor"]==500 and award["total_minor"]==16500
            assert award["pricing_bridge"]=="V2_SNAPSHOT_MATCH"
            order=ok(a.get(A+"/orders/"+award["order_id"]))
            assert order["lines"][0]["price_minor"]==8000
            assert order["price_snapshot"]==award["price_snapshot"]
            assert order["merchandise_total_minor"]==16000 and order["state"]=="DRAFT"
            assert stock(a)["price_minor"]==12550 and stock(a)["stock_available"]==5
            assert ok(a.get(path+"/fulfillment"))["order"]["order_id"]==order["order_id"]
            assert len(ok(a.get(A+"/rfqs"))["items"])==1
            assert ok(b.get(A+"/rfqs"))["items"]==[]
    finally:
        close()

def test_cart_account_wish_pending_obligation_blocks_checkout():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-wish-owner"),sign(b,mail,"h00-wish-other")
            cart=ok(add(a,sa,new_cart(a,sa)))
            items=ok(a.get(A+"/carts"))["items"]
            assert len(items)==1 and items[0]["cart_id"]==cart["id"] and items[0]["line_count"]==1
            assert set(items[0])=={"cart_id","name","state","revision","line_count","updated_at"}
            assert ok(b.get(A+"/carts"))["items"]==[]
            assert ok(a.post(A+"/return",json={"target":"CART","cart_id":cart["id"]},headers=head(sa)))["auto_execute"] is False
            assert b.post(A+"/return",json={"target":"CART","cart_id":cart["id"]},headers=head(sb)).status_code==404
            body={"expected_revision":0,"cart_id":cart["id"],"title":"Deseo de ejemplo","story":"Lectura ficticia","beneficiary":"self","consent":True}
            assert b.post(W+"/draft",json=body,headers=head(sb)).status_code==404
            wish=ok(a.post(W+"/draft",json=body,headers=head(sa)))
            path=W+"/"+wish["wish_id"]
            preview=ok(a.get(path+"/preview"))
            pub=ok(a.post(path+"/publish",json={"expected_revision":wish["revision"],"preview_token":preview["preview_token"],"confirm":True},headers=head(sa)))
            assert pub["state"]=="PUBLISHED_TEST"
            assert ok(a.get(A+"/wishes"))["items"][0]["wish_id"]==wish["wish_id"]
            contribution=ok(b.post(path+"/review",json={"expected_revision":pub["revision"],"amount_minor":100},headers=head(sb)))
            assert contribution["state"]=="PENDING"
            assert b.post(path+"/pay",json={"expected_revision":contribution["revision"],"contribution_id":contribution["contribution_id"],"confirm":True},headers=head(sb)).status_code==503
            assert a.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(sa)).status_code==409
            assert stock(a)["stock_available"]==5
    finally:
        close()

def test_confirm_cancel_reverses_real_inventory_once():
    app,mail,close=make_smoke_app(enable_checkout=True)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-cancel-buyer"),sign(b,mail,"h00-cancel-seller")
            merchant=seller_fixture(app,b,sb)
            cart=ok(add(a,sa,new_cart(a,sa)))
            q=ok(a.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(sa)))
            o=ok(a.post(P+"/checkout/confirm",json={"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":25100},headers=head(sa)))
            assert stock(a)["stock_available"]==3
            path=P+"/orders/"+o["order_id"]+"/transition"
            seller_orders=ok(b.get("/api/ama/v1/seller/orders/"+merchant))["items"]
            assert seller_orders[0]["order_id"]==o["order_id"]
            payload={"expected_revision":o["revision"],"group_id":o["groups"][0]["group_id"],"next_state":"CANCELLED"}
            key=head(sa,"cancel-once")
            cancelled=ok(a.post(path,json=payload,headers=key))
            assert cancelled["state"]=="CANCELLED" and stock(a)["stock_available"]==5
            assert ok(a.post(path,json=payload,headers=key))==cancelled
            assert a.post(path,json={**payload,"expected_revision":cancelled["revision"]},headers=head(sa)).status_code==409
            assert stock(a)["stock_available"]==5
            with app.state.h00_test_sessions() as s:
                rows=s.execute(select(h01.reversals)).mappings().all()
                assert len(rows)==1 and rows[0]["order_id"]==o["order_id"]
            assert b.post(path,json={"expected_revision":cancelled["revision"],"group_id":o["groups"][0]["group_id"],"next_state":"PROCESSING_SIMULATED"},headers=head(sb)).status_code==409
    finally:
        close()
