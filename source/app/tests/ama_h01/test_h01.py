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


def test_expiry_boundary_and_historical_replay(db):
    from rio_pey_codi.ama_h01 import reservations
    _,e,_=db; p=PRINCIPALS["test-buyer-a"]
    start=datetime(2026,1,1,tzinfo=timezone.utc); time=[start]
    cp=catalog_ports(lambda:time[0])
    x={"lines":[{"offer_id":"test-offer-a","qty":2,"expected_revision":1}],"expires_at":(start+timedelta(minutes=1)).isoformat(),"operation_id":"temporal-reserve"}
    with e.begin() as u:r=cp["catalog.reserve"](p,x,u)
    time[0]=start+timedelta(minutes=1)
    y={"reservation_id":r["reservation_id"],"operation_id":"temporal-commit"}
    with pytest.raises(HTTPException) as exc:
        with e.begin() as u:cp["catalog.commit"](p,y,u)
    assert exc.value.status_code==409
    with e.begin() as u:
        # Failed caller transaction rolls back the lazy expiry too; no consumption.
        assert row(u,reservations,reservation_id=r["reservation_id"])["state"]=="HELD"
        assert row(u,offers,offer_id="test-offer-a")["stock"]==5
        assert cp["catalog.reserve"](p,x,u)==r  # historical receipt, not current state
        y["operation_id"]="temporal-release"
        assert cp["catalog.release"](p,y,u)=={"state":"EXPIRED"}
        assert cp["catalog.release"](p,y,u)=={"state":"EXPIRED"}
        assert row(u,offers,offer_id="test-offer-a")["held"]==0
        assert row(u,offers,offer_id="test-offer-a")["stock"]==5
        assert row(u,reservations,reservation_id=r["reservation_id"])["state"]=="EXPIRED"

def _reverse_fixture(p,x,u):
    return {"authorized":True,"actor":p["user_id"],**{k:x[k] for k in ("order_id","group_id","reservation_id","lines")}}

def _consumed_pair(e,cp,p):
    expiry=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()
    with e.begin() as u:
        r=cp["catalog.reserve"](p,{"lines":[{"offer_id":"test-offer-a","qty":2,"expected_revision":1},{"offer_id":"test-offer-b","qty":1,"expected_revision":1}],"expires_at":expiry,"operation_id":"pair"},u)
        assert cp["catalog.commit"](p,{"reservation_id":r["reservation_id"],"operation_id":"pair-consume"},u)=={"state":"CONSUMED"}
    return {"order_id":"test-order-reversal","reservation_id":r["reservation_id"]}

def test_reverse_group_isolation_and_exact_once(db):
    from rio_pey_codi.ama_h01 import reversals,reservations
    _,e,_=db;p=PRINCIPALS["test-buyer-a"];cp=catalog_ports(reverse_authorize=_reverse_fixture)
    base=_consumed_pair(e,cp,p)
    a=dict(base,group_id="group-a",lines=[{"offer_id":"test-offer-a","qty":2}],operation_id="rev-a")
    b=dict(base,group_id="group-b",lines=[{"offer_id":"test-offer-b","qty":1}],operation_id="rev-b")
    with e.begin() as u:
        assert row(u,offers,offer_id="test-offer-a")["stock"]==3
        assert row(u,offers,offer_id="test-offer-b")["stock"]==2
        ra=cp["catalog.reverse_consumption"](p,a,u)
        assert ra==dict({k:a[k] for k in ("order_id","group_id","reservation_id","lines")},state="REVERSED")
        assert cp["catalog.reverse_consumption"](p,a,u)==ra
        assert cp["catalog.reverse_consumption"](p,dict(a,operation_id="rev-a-new"),u)==ra
        assert row(u,offers,offer_id="test-offer-a")["stock"]==5
        assert row(u,offers,offer_id="test-offer-b")["stock"]==2
        assert row(u,reservations,reservation_id=base["reservation_id"])["state"]=="CONSUMED"
    for bad in (dict(a,lines=[{"offer_id":"test-offer-a","qty":1}]),dict(a,operation_id="changed",lines=[{"offer_id":"test-offer-a","qty":1}]),dict(a,group_id="extra-a",operation_id="extra"),dict(b,order_id="another-order",operation_id="wrong-order")):
        with pytest.raises(HTTPException) as ex:
            with e.begin() as u:cp["catalog.reverse_consumption"](p,bad,u)
        assert ex.value.status_code==409
    with e.begin() as u:
        assert cp["catalog.reverse_consumption"](p,b,u)["state"]=="REVERSED"
        assert row(u,offers,offer_id="test-offer-b")["stock"]==3
        assert len(u.execute(select(reversals)).all())==2

def test_reverse_denials_rollback_restart_and_race(db):
    from rio_pey_codi.ama_h01 import reversals
    _,e,url=db;p=PRINCIPALS["test-buyer-a"];cp=catalog_ports(reverse_authorize=_reverse_fixture)
    base=_consumed_pair(e,cp,p)
    a=dict(base,group_id="group-a",lines=[{"offer_id":"test-offer-a","qty":2}],operation_id="reverse-race")
    for port,who,want in ((catalog_ports(),p,503),(catalog_ports(reverse_authorize=lambda p,x,u:{"authorized":False}),p,403),(cp,PRINCIPALS["test-buyer-b"],404),(cp,PRINCIPALS[None],401)):
        with pytest.raises(HTTPException) as ex:
            with e.begin() as u:port["catalog.reverse_consumption"](who,a,u)
        assert ex.value.status_code==want
    with pytest.raises(RuntimeError):
        with e.begin() as u:
            assert cp["catalog.reverse_consumption"](p,a,u)["state"]=="REVERSED"
            raise RuntimeError("synthetic order cancellation rollback")
    with e.begin() as u:
        assert row(u,offers,offer_id="test-offer-a")["stock"]==3
        assert not u.execute(select(reversals)).all()
    def run(i):
        with e.begin() as u:return cp["catalog.reverse_consumption"](p,dict(a,operation_id="race-"+str(i)),u)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,[1,2]))
    assert results[0]==results[1]
    app2,e2=make_app(url)
    try:
        with e2.begin() as u:
            assert row(u,offers,offer_id="test-offer-a")["stock"]==5
            assert len(u.execute(select(reversals)).all())==1
            assert cp["catalog.reverse_consumption"](p,dict(a,operation_id="restart"),u)==results[0]
            assert row(u,offers,offer_id="test-offer-a")["stock"]==5
        with TestClient(app2) as c:
            assert c.post(P+"/reverse_consumption",json=a,headers=A).status_code==404
    finally:e2.dispose()


def test_reverse_trusted_allocation_and_no_partial_credit(db):
    from rio_pey_codi.ama_h01 import reversals
    _,e,_=db;p=PRINCIPALS["test-buyer-a"];base=_consumed_pair(e,catalog_ports(),p)
    a=dict(base,group_id="group-a",lines=[{"offer_id":"test-offer-a","qty":2}],operation_id="authorized")
    eligibility={"state":"UNFULFILLED","revision":1}
    def authority(principal,request,u):
        # Independently fixed group allocation, not echoed caller values.
        if principal["user_id"]!="test-buyer-a" or eligibility!={"state":"UNFULFILLED","revision":1}:return {"authorized":False}
        if any(request[k]!=a[k] for k in ("order_id","group_id","reservation_id","lines")):return {"authorized":False}
        return {"authorized":True,"actor":"test-buyer-a",**{k:a[k] for k in ("order_id","group_id","reservation_id","lines")}}
    cp=catalog_ports(reverse_authorize=authority)
    for bad,change in ((dict(a,group_id="foreign-group"),None),(dict(a,lines=[{"offer_id":"test-offer-b","qty":1}]),None),(a,{"revision":2}),(a,{"state":"FULFILLED"})):
        eligibility.update(state="UNFULFILLED",revision=1)
        if change:eligibility.update(change)
        with pytest.raises(HTTPException) as ex:
            with e.begin() as u:cp["catalog.reverse_consumption"](p,bad,u)
        assert ex.value.status_code==403
    # Even a faulty trusted adapter cannot exceed original consumption.
    bad=dict(a,group_id="invalid-multi",operation_id="invalid-multi",lines=[{"offer_id":"test-offer-a","qty":2},{"offer_id":"test-offer-b","qty":2}])
    with e.begin() as u:
        with pytest.raises(HTTPException) as ex:catalog_ports(reverse_authorize=_reverse_fixture)["catalog.reverse_consumption"](p,bad,u)
        assert ex.value.status_code==409
        assert row(u,offers,offer_id="test-offer-a")["stock"]==3
        assert row(u,offers,offer_id="test-offer-b")["stock"]==2
        assert not u.execute(select(reversals)).all()
    eligibility.update(state="UNFULFILLED",revision=1)
    with e.begin() as u:assert cp["catalog.reverse_consumption"](p,a,u)["state"]=="REVERSED"


def test_reverse_adapter_alias_and_strict_receipt(db):
    from copy import deepcopy
    from rio_pey_codi.ama_h01 import reversals
    _,e,_=db;p=deepcopy(PRINCIPALS["test-buyer-a"])
    base=_consumed_pair(e,catalog_ports(),p)
    a=dict(base,group_id="group-a",lines=[{"offer_id":"test-offer-a","qty":1}],operation_id="alias-test")
    snapshot=deepcopy(a); principal=deepcopy(p)
    def mutate_lines(p,x,u):
        x["lines"][0]["qty"]=2
        return _reverse_fixture(p,x,u)
    def mutate_principal(p,x,u):
        p["roles"].append("OPERATOR")
        return _reverse_fixture(p,x,u)
    def bool_quantity(p,x,u):
        return dict(_reverse_fixture(p,x,u),lines=[{"offer_id":"test-offer-a","qty":True}])
    for callback in (mutate_lines,mutate_principal,bool_quantity):
        with pytest.raises(HTTPException) as ex:
            with e.begin() as u:catalog_ports(reverse_authorize=callback)["catalog.reverse_consumption"](p,a,u)
        assert ex.value.status_code==403
        assert a==snapshot and p==principal
        with e.begin() as u:
            assert row(u,offers,offer_id="test-offer-a")["stock"]==3
            assert not u.execute(select(reversals)).all()
    with e.begin() as u:
        assert catalog_ports(reverse_authorize=_reverse_fixture)["catalog.reverse_consumption"](p,a,u)["lines"]==a["lines"]
        assert row(u,offers,offer_id="test-offer-a")["stock"]==4

def test_reverse_durable_group_fixture_atomic_replay_and_fulfillment(db):
    from sqlalchemy import MetaData,Table,Column,String,Integer,insert,update
    from rio_pey_codi.ama_h01 import reversals
    _,e,url=db;p=PRINCIPALS["test-buyer-a"];base=_consumed_pair(e,catalog_ports(),p)
    md=MetaData()
    groups=Table("ama_h01_test_group_authority",md,Column("group_id",String(120),primary_key=True),
                 Column("order_id",String(120),nullable=False),Column("reservation_id",String(120),nullable=False),
                 Column("owner",String(120),nullable=False),Column("offer_id",String(120),nullable=False),
                 Column("qty",Integer,nullable=False),Column("state",String(20),nullable=False),Column("revision",Integer,nullable=False))
    md.create_all(e)
    a=dict(base,group_id="group-a",lines=[{"offer_id":"test-offer-a","qty":2}],operation_id="durable-cancel-a")
    b=dict(base,group_id="group-b",lines=[{"offer_id":"test-offer-b","qty":1}],operation_id="durable-cancel-b")
    def acquire(u,gid):
        # Test-only synthetic H02 authority; lock group BEFORE H01 gate.
        u.execute(update(groups).where(groups.c.group_id==gid).values(revision=groups.c.revision))
        return row(u,groups,group_id=gid)
    def authority(principal,request,u):
        g=acquire(u,request["group_id"])
        if not g or g["owner"]!=principal["user_id"]:return {"authorized":False}
        fixed={"order_id":g["order_id"],"group_id":g["group_id"],"reservation_id":g["reservation_id"],
               "lines":[{"offer_id":g["offer_id"],"qty":g["qty"]}]}
        if any(request[k]!=v for k,v in fixed.items()):return {"authorized":False}
        if g["state"]=="CANCELLED":
            receipt=row(u,reversals,order_id=g["order_id"],group_id=g["group_id"])
            if not receipt or receipt["reservation_id"]!=g["reservation_id"] or receipt["actor"]!=g["owner"]:return {"authorized":False}
            import json
            if json.loads(receipt["lines"])!=fixed["lines"]:return {"authorized":False}
        elif g["state"]!="UNFULFILLED" or g["revision"]!=1:return {"authorized":False}
        return {"authorized":True,"actor":g["owner"],**fixed}
    cp=catalog_ports(reverse_authorize=authority)
    def cancel(u,x):
        result=cp["catalog.reverse_consumption"](p,x,u)
        u.execute(update(groups).where(groups.c.group_id==x["group_id"],groups.c.state=="UNFULFILLED").values(state="CANCELLED",revision=2))
        return result
    try:
        with e.begin() as u:
            for x in (a,b):
                u.execute(insert(groups).values(group_id=x["group_id"],order_id=x["order_id"],reservation_id=x["reservation_id"],
                    owner=p["user_id"],offer_id=x["lines"][0]["offer_id"],qty=x["lines"][0]["qty"],state="UNFULFILLED",revision=1))
        with pytest.raises(RuntimeError):
            with e.begin() as u:
                cancel(u,a)
                raise RuntimeError("rollback both synthetic group and inventory")
        with e.begin() as u:
            assert row(u,groups,group_id="group-a")["state"]=="UNFULFILLED"
            assert row(u,offers,offer_id="test-offer-a")["stock"]==3
            assert not u.execute(select(reversals)).all()
        with e.begin() as u:receipt=cancel(u,a)
        app2,e2=make_app(url)
        try:
            with e2.begin() as u:
                assert row(u,groups,group_id="group-a")["state"]=="CANCELLED"
                assert cancel(u,a)==receipt
                assert cancel(u,dict(a,operation_id="durable-new-key"))==receipt
                assert row(u,offers,offer_id="test-offer-a")["stock"]==5
                assert len(u.execute(select(reversals)).all())==1
            with pytest.raises(HTTPException) as ex:
                with e2.begin() as u:cancel(u,dict(a,lines=[{"offer_id":"test-offer-a","qty":1}]))
            assert ex.value.status_code==403
            with e2.begin() as u:
                acquire(u,"group-b")
                u.execute(update(groups).where(groups.c.group_id=="group-b").values(state="FULFILLED",revision=2))
            with pytest.raises(HTTPException) as ex:
                with e2.begin() as u:cancel(u,b)
            assert ex.value.status_code==403
            with e2.begin() as u:
                assert row(u,offers,offer_id="test-offer-b")["stock"]==2
                assert row(u,groups,group_id="group-b")["state"]=="FULFILLED"
                assert len(u.execute(select(reversals)).all())==1
        finally:e2.dispose()
    finally:md.drop_all(e)


@pytest.mark.parametrize("winner",["cancel","fulfill"])
def test_pg_reverse_vs_fulfillment_observed_lock(db,winner):
    """Two PostgreSQL transactions; synthetic group authority only, not H02 composition."""
    from sqlalchemy import MetaData,Table,Column,String,Integer,insert,update,text
    from threading import Event
    from queue import Queue
    from time import monotonic,sleep
    from rio_pey_codi.ama_h01 import reversals
    _,e,url=db
    if e.dialect.name!="postgresql":pytest.skip("requires real PostgreSQL row locks and pg_blocking_pids")
    p=PRINCIPALS["test-buyer-a"]
    base=_consumed_pair(e,catalog_ports(),p)
    x=dict(base,group_id="group-race",lines=[{"offer_id":"test-offer-a","qty":2}],operation_id="race-cancel")
    md=MetaData()
    group=Table("ama_h01_test_race_authority",md,Column("group_id",String(120),primary_key=True),
                Column("order_id",String(120),nullable=False),Column("reservation_id",String(120),nullable=False),
                Column("owner",String(120),nullable=False),Column("offer_id",String(120),nullable=False),
                Column("qty",Integer,nullable=False),Column("state",String(20),nullable=False),Column("revision",Integer,nullable=False))
    md.create_all(e)
    def locked(u):
        return u.execute(select(group).where(group.c.group_id=="group-race").with_for_update()).mappings().one()
    def authority(principal,request,u):
        g=locked(u)
        fixed={"order_id":g["order_id"],"group_id":g["group_id"],"reservation_id":g["reservation_id"],
               "lines":[{"offer_id":g["offer_id"],"qty":g["qty"]}]}
        if principal["user_id"]!=g["owner"] or any(request[k]!=v for k,v in fixed.items()):
            return {"authorized":False}
        if g["state"]=="CANCELLED":
            import json
            prior=row(u,reversals,order_id=g["order_id"],group_id=g["group_id"])
            if not prior or prior["reservation_id"]!=g["reservation_id"] or prior["actor"]!=g["owner"] or json.loads(prior["lines"])!=fixed["lines"]:
                return {"authorized":False}
        elif g["state"]!="UNFULFILLED" or g["revision"]!=1:return {"authorized":False}
        return {"authorized":True,"actor":g["owner"],**fixed}
    cp=catalog_ports(reverse_authorize=authority)
    def action(u,kind):
        g=locked(u)
        if g["state"]!="UNFULFILLED" or g["revision"]!=1:return 409
        if kind=="cancel":
            assert cp["catalog.reverse_consumption"](p,x,u)["state"]=="REVERSED"
        state="CANCELLED" if kind=="cancel" else "FULFILLED"
        assert u.execute(update(group).where(group.c.group_id==g["group_id"],group.c.revision==1).values(state=state,revision=2)).rowcount==1
        return 200
    release=Event();first_ready=Queue();second_pid=Queue()
    loser="fulfill" if winner=="cancel" else "cancel"
    def first():
        with e.begin() as u:
            u.execute(text("SET LOCAL lock_timeout = '10s'"))
            pid=u.execute(text("SELECT pg_backend_pid()")).scalar_one()
            status=action(u,winner)
            first_ready.put((pid,status))
            if not release.wait(15):raise RuntimeError("monitor did not release first transaction")
            return status
    def second():
        with e.begin() as u:
            u.execute(text("SET LOCAL lock_timeout = '10s'"))
            second_pid.put(u.execute(text("SELECT pg_backend_pid()")).scalar_one())
            return action(u,loser)
    try:
        with e.begin() as u:
            u.execute(insert(group).values(group_id=x["group_id"],order_id=x["order_id"],reservation_id=x["reservation_id"],
                     owner=p["user_id"],offer_id="test-offer-a",qty=2,state="UNFULFILLED",revision=1))
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(first)
            try:
                pid1,status=first_ready.get(timeout=8)
                assert status==200
                s=pool.submit(second)
                pid2=second_pid.get(timeout=8)
                assert pid1!=pid2
                deadline=monotonic()+5
                blocked=False
                while monotonic()<deadline:
                    with e.connect() as observer:
                        blockers=observer.execute(text("SELECT pg_blocking_pids(:pid)"),{"pid":pid2}).scalar_one()
                    if pid1 in blockers:
                        blocked=True
                        break
                    sleep(.02)
                assert blocked,"no PostgreSQL lock wait observed"
            finally:release.set()
            assert f.result(timeout=12)==200
            assert s.result(timeout=12)==409
        # Fresh connection after both commits: one terminal group and one or zero stock credits.
        with e.begin() as u:
            g=locked(u)
            assert g["state"]==("CANCELLED" if winner=="cancel" else "FULFILLED")
            assert g["revision"]==2
            assert row(u,offers,offer_id="test-offer-a")["stock"]==(5 if winner=="cancel" else 3)
            assert row(u,offers,offer_id="test-offer-b")["stock"]==2
            assert len(u.execute(select(reversals)).all())==(1 if winner=="cancel" else 0)
        app2,e2=make_app(url)
        try:
            if winner=="cancel":
                with e2.begin() as u:
                    assert cp["catalog.reverse_consumption"](p,dict(x,operation_id="race-historical-replay"),u)["state"]=="REVERSED"
                    assert row(u,offers,offer_id="test-offer-a")["stock"]==5
                    assert len(u.execute(select(reversals)).all())==1
            else:
                with pytest.raises(HTTPException) as ex:
                    with e2.begin() as u:cp["catalog.reverse_consumption"](p,x,u)
                assert ex.value.status_code==403
                with e2.begin() as u:assert row(u,offers,offer_id="test-offer-a")["stock"]==3
        finally:e2.dispose()
    finally:md.drop_all(e)
