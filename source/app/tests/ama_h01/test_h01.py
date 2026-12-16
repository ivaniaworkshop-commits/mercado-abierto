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
