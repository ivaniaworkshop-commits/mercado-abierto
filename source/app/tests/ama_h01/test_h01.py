import os
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from fastapi import HTTPException
import pytest
from sqlalchemy import select
from rio_pey_codi.ama_h01 import catalog_ports, offers, row, metadata
from harness import make_app, PRINCIPALS
A={"X-AMA-Test-Principal":"test-seller-a"}
B={"X-AMA-Test-Principal":"test-seller-b"}
P="/api/ama/v1/seller"
def h(a,key): return dict(a,**{"Idempotency-Key":key})
@pytest.fixture
def db(tmp_path):
    url=os.environ.get("AMA_H01_POSTGRES") or "sqlite:///"+str(tmp_path/"test.db")
    app,e=make_app(url,seed=True)
    yield app,e,url
    metadata.drop_all(e);e.dispose()
def payload(**kw):
    return dict({"name":"Producto ficticio nuevo","description":"Descripción sintética","category":"Juguetes","sku":"NUEVO","unit":"pieza","price_minor":12550,"stock":5,"published":True,"image_ref":"fixture-raster"},**kw)
def test_api_and_restart(db):
    app,e,url=db
    with TestClient(app) as c:
        path=P+"/stores/test-merchant-a/offers"
        assert c.post(path,json=payload(),headers=h({},"guest")).status_code==401
        assert c.post(path,json=payload(),headers=h(B,"foreign")).status_code==403
        assert c.post(path,json=payload(price_minor=1.5),headers=h(A,"bad")).status_code==422
        r=c.post(path,json=payload(),headers=h(A,"create"));assert r.status_code==201,r.text
        item=r.json();oid=item["offer_id"]
        assert c.post(path,json=payload(),headers=h(A,"create")).json()==item
        assert c.post(path,json=payload(stock=4),headers=h(A,"create")).status_code==409
        public=c.get(P+"/catalog/"+oid).json();assert public["price_minor"]==12550 and "sku" not in public and "held" not in public
        import hashlib
        photo=c.get(public["image_ref"])
        assert photo.headers["content-type"]=="image/png"
        assert hashlib.sha256(photo.content).hexdigest()=="ef9b32af0da76a9943a490d5343cef221651d437da40eae6a363a1e55f0a7b25"
        edit=payload(stock=8,expected_revision=1)
        assert c.put(P+"/offers/"+oid,json=edit,headers=h(B,"deny")).status_code==403
        assert c.put(P+"/offers/"+oid,json=edit,headers=h(A,"edit")).json()["revision"]==2
        assert c.put(P+"/offers/"+oid,json=edit,headers=h(A,"stale")).status_code==409
        assert c.get(P+"/catalog/"+oid).json()["stock_available"]==8
        assert len(c.get(P+"/offers/"+oid+"/history",headers=A).json())==2
        assert c.get(P+"/orders/test-merchant-b",headers=B).json()["items"]==[]
        assert c.get(P+"/cash/test-merchant-a",headers=A).json()["draft_value_minor"]==25100
    app2,e2=make_app(url)
    with TestClient(app2) as c:
        assert c.get(P+"/catalog/"+oid).json()["stock_available"]==8
        assert c.put(P+"/offers/"+oid,json=payload(stock=8,published=False,expected_revision=2),headers=h(A,"retire")).status_code==200
        assert c.get(P+"/catalog/"+oid).status_code==404
        assert oid not in [x["offer_id"] for x in c.get(P+"/catalog").json()["items"]]
    e2.dispose()
def test_ports_atomic_concurrent_and_replay(db):
    _,e,_=db;ports=catalog_ports();p=PRINCIPALS["test-buyer-a"]
    expiry=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()
    def reserve(i):
        x={"lines":[{"offer_id":"test-offer-a","qty":4,"expected_revision":1}],"expires_at":expiry,"operation_id":str(i)}
        try:
            with e.begin() as u: return x,ports["catalog.reserve"](p,x,u)
        except HTTPException as ex: return x,ex.status_code
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(reserve,[1,2]))
    assert sorted([409 if v==409 else 200 for _,v in results])==[200,409]
    x,r=next((x,v) for x,v in results if isinstance(v,dict))
    with e.begin() as u:
        assert ports["catalog.reserve"](p,x,u)==r
        assert ports["catalog.get_offer"](p,{"offer_id":"test-offer-a"},u)["stock_available"]==1
    with pytest.raises(HTTPException):
        with e.begin() as u: ports["catalog.release"](PRINCIPALS["test-buyer-b"],{"reservation_id":r["reservation_id"],"operation_id":"other"},u)
    with e.begin() as u:
        y={"reservation_id":r["reservation_id"],"operation_id":"consume"}
        assert ports["catalog.commit"](p,y,u)=={"state":"CONSUMED"}
        assert ports["catalog.commit"](p,y,u)=={"state":"CONSUMED"}
        assert row(u,offers,offer_id="test-offer-a")["stock"]==1
    with pytest.raises(HTTPException):
        with e.begin() as u: ports["catalog.reserve"](p,{"lines":[{"offer_id":"test-offer-b","qty":1,"expected_revision":1},{"offer_id":"test-offer-a","qty":100,"expected_revision":3}],"expires_at":expiry,"operation_id":"atomic"},u)
    with e.begin() as u:
        assert row(u,offers,offer_id="test-offer-b")["held"]==0
        r=ports["catalog.reserve"](p,{"lines":[{"offer_id":"test-offer-b","qty":2,"expected_revision":1}],"expires_at":expiry,"operation_id":"hold"},u)
        y={"reservation_id":r["reservation_id"],"operation_id":"release"}
        assert ports["catalog.release"](p,y,u)=={"state":"RELEASED"}
        assert ports["catalog.release"](p,y,u)=={"state":"RELEASED"}
        assert row(u,offers,offer_id="test-offer-b")["held"]==0


def test_store_info_revision_and_restart(db):
    app,e,url=db
    target=P+"/stores/test-merchant-a"
    d={"merchant_id":"test-merchant-a","name":"Ficha ficticia A","description":"Descripción actualizada","expected_revision":1}
    with TestClient(app) as c:
        assert c.get(target).json()=={"merchant_id":"test-merchant-a","name":"Tienda ficticia","description":"","revision":1}
        assert c.get(P+"/stores/unknown-fixture").status_code==404
        assert c.put(P+"/store",json=d,headers=h({},"store-guest")).status_code==401
        assert c.put(P+"/store",json=d,headers=h(B,"store-cross")).status_code==403
        r=c.put(P+"/store",json=d,headers=h(A,"store-update")); assert r.status_code==200,r.text
        expected={"merchant_id":"test-merchant-a","name":d["name"],"description":d["description"],"revision":2}
        assert r.json()==expected
        assert c.put(P+"/store",json=d,headers=h(A,"store-update")).json()==expected
        assert c.put(P+"/store",json=dict(d,name="Otra ficha"),headers=h(A,"store-update")).status_code==409
        assert c.put(P+"/store",json=d,headers=h(A,"store-stale")).status_code==409
        assert c.get(target).json()==expected
        assert c.get(P+"/mine/test-merchant-a",headers=A).json()["store"]==expected
        assert c.get(P+"/mine/test-merchant-a",headers=B).status_code==403
    app2,e2=make_app(url)
    try:
        with TestClient(app2) as c:
            assert c.get(target).json()==expected
            assert c.get(P+"/mine/test-merchant-a",headers=A).json()["store"]==expected
    finally:e2.dispose()

def test_orders_positive_cash_negative_and_read_only(db):
    app,e,url=db
    order_path=P+"/orders/test-merchant-a"
    cash_path=P+"/cash/test-merchant-a"
    order={"order_id":"test-order-a","state":"DRAFT","lines":[{"offer_id":"test-offer-a","merchant_id":"test-merchant-a","qty":2,"price_minor":12550}]}
    report={"mode":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED","orders":1,"draft_value_minor":25100}
    with TestClient(app) as c:
        assert c.get(order_path,headers=A).json()=={"items":[order],"mode":"SIMULATED_ONLY"}
        assert c.get(cash_path,headers=A).json()==report
        assert c.get(P+"/orders/test-merchant-b",headers=B).json()=={"items":[],"mode":"SIMULATED_ONLY"}
        assert c.get(P+"/cash/test-merchant-b",headers=B).json()==dict(report,orders=0,draft_value_minor=0)
        for path in (order_path,cash_path):
            assert c.get(path).status_code==401
            for headers in (B,{"X-AMA-Test-Principal":"test-buyer-a"},{"X-AMA-Test-Principal":"test-operator"}):
                assert c.get(path,headers=headers).status_code==403
            assert c.post(path,headers=A,json={}).status_code==405
            assert c.put(path,headers=A,json={}).status_code==405
        assert c.get(P+"/cash/test-merchant-b",headers=A).status_code==403
        assert c.get(cash_path,headers=A).json()==report
        assert c.get(P+"/catalog/test-offer-a").json()["stock_available"]==5

def test_reports_dependency_and_projection(db):
    from fastapi import FastAPI
    from rio_pey_codi.ama_h01 import build_router
    from harness import FIX
    _,e,_=db
    def principal():return PRINCIPALS["test-seller-a"]
    def app_for(adapter=None):
        ports={"h01.uow":e.begin}
        if adapter is not None:ports["orders.list"]=adapter
        app=FastAPI();app.include_router(build_router(ports=ports,principal_dependency=principal));return app
    with TestClient(app_for()) as c:
        for path in ("/orders/test-merchant-a","/cash/test-merchant-a"):
            assert c.get(P+path).status_code==503
    def synthetic_adapter(p,x,u):
        assert p==PRINCIPALS["test-seller-a"] and x=={"scope":"seller","cursor":None,"limit":100}
        # Derived test-only adversarial response; frozen fixture itself remains unchanged.
        a=dict(FIX["order"]["lines"][0],private_note="synthetic-private")
        b={"offer_id":"test-offer-b","merchant_id":"test-merchant-b","qty":3,"price_minor":9000}
        return {"items":[dict(FIX["order"],lines=[a,b],private_note="synthetic-private"),
                         dict(FIX["order"],order_id="test-order-confirmed",state="CONFIRMED",lines=[a]),
                         dict(FIX["order"],order_id="test-order-foreign",lines=[b])]}
    with TestClient(app_for(synthetic_adapter)) as c:
        response=c.get(P+"/orders/test-merchant-a").json()
        assert [o["order_id"] for o in response["items"]]==["test-order-a","test-order-confirmed"]
        for o in response["items"]:
            assert set(o)=={"order_id","state","lines"}
            assert o["lines"]==[FIX["order"]["lines"][0]]
        assert c.get(P+"/cash/test-merchant-a").json()=={"mode":"SIMULATED_ONLY","bank_settlement":"NOT_VERIFIED","orders":2,"draft_value_minor":25100}
