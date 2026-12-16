import json
from datetime import datetime,timezone
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from .harness import make_app, orders
from rio_pey_codi.ama_h04 import rfqs
import pytest

P="/api/ama/v1/rfq"
A="test-buyer-a"; B="test-buyer-b"; SA="test-seller-a"; SB="test-seller-b"
def headers(who,key=None):
    return {"X-Test-Principal":who,"X-Test-CSRF":"fixture","Idempotency-Key":key or uuid4().hex}
def send(c,who,method,path,b=None,key=None,status=200):
    res=c.request(method,P+path,json=b,headers=headers(who,key))
    assert res.status_code==status,res.text
    return res.json()
def request():
    return {"lines":[{"requested_product_id":"test-requested-a","qty":2,"spec":"Artículo ficticio"}],"deadline":"2027-01-01T00:00:00Z","delivery_mode":"PICKUP_TEST"}
def open_r(c):
    r=send(c,A,"POST","",request())
    path="/"+r["rfq_id"]
    r=send(c,A,"POST",path+"/publish",{"expected_revision":1})
    return path,r
def quote(rev,which="a"):
    return {"expected_revision":rev,"merchant_id":"test-merchant-"+which,"lines":[{"requested_product_id":"test-requested-a","offer_id":"test-offer-"+which,"expected_revision":1,"qty":2,"unit":"pieza" if which=="a" else "paquete","price_minor":12550 if which=="a" else 9000}],"lead_days":2,"valid_until":"2026-12-30T00:00:00Z","logistics":"TEST_ONLY","logistics_minor":100}
def award(r,o=None):
    o=o or r["offers"][0]
    return {"expected_revision":r["revision"],"offer_id":o["offer_id"],"offer_revision":o["revision"],"confirmed":True}
@pytest.fixture
def env(tmp_path):
    url="sqlite:///"+str(tmp_path/"db.sqlite")
    now=[datetime(2026,12,15,tzinfo=timezone.utc)]
    app,engine,ports=make_app(url,now)
    with TestClient(app) as c:
        yield c,url,engine,ports,now
    engine.dispose()
def test_vertical(env):
    c,url,engine,ports,now=env
    path,r=open_r(c)
    assert send(c,B,"GET","?scope=public")["items"][0]["rfq_id"]==r["rfq_id"]
    a=send(c,SA,"POST",path+"/offers",quote(2))
    assert len(a["offers"])==1
    b=send(c,SB,"POST",path+"/offers",quote(3,"b"))
    assert len(b["offers"])==1 and b["offers"][0]["merchant_id"]=="test-merchant-b"
    r=send(c,A,"GET",path)
    assert [x["total_minor"] for x in r["offers"]]==[25200,18100]
    assert "offers" not in send(c,B,"GET",path)
    r=send(c,A,"POST",path+"/clarifications",{"expected_revision":4,"offer_id":r["offers"][0]["offer_id"],"text":"Confirmar unidad"})
    assert r["offers"][0]["clarifications"][0]["side"]=="BUYER"
    data=award(r)
    send(c,B,"POST",path+"/accept",data,status=403)
    result=send(c,A,"POST",path+"/accept",data,key="award1")
    assert result["award"]["order_state"]=="DRAFT"
    assert [x["state"] for x in result["offers"]]==["ACCEPTED","NOT_AWARDED"]
    assert send(c,A,"POST",path+"/accept",data,key="award1")==result
    send(c,A,"POST",path+"/accept",{**data,"confirmed":False},key="award1",status=409)
    send(c,A,"POST",path+"/accept",award(result,result["offers"][1]),status=409)
    send(c,A,"POST",path+"/cancel",{"expected_revision":result["revision"]},status=409)
    with engine.connect() as s: assert s.scalar(select(func.count()).select_from(orders))==1
    engine.dispose()
    app,engine2,_=make_app(url,now)
    with TestClient(app) as other:
        assert send(other,A,"GET",path)==result
        assert send(other,A,"POST",path+"/accept",data,key="award1")==result
        assert send(other,A,"GET",path+"/fulfillment")["order"]["state"]=="DRAFT"
        send(other,B,"GET",path+"/fulfillment",status=403)
    engine2.dispose()
def test_guards(env):
    c,_,engine,ports,now=env
    res=c.post(P,json=request(),headers={"X-Test-CSRF":"fixture","Idempotency-Key":"guest"})
    assert res.status_code==401
    assert c.post(P,json=request(),headers={"X-Test-Principal":A}).status_code==403
    send(c,A,"POST","",{**request(),"lines":[{"requested_product_id":"x","qty":True,"spec":"x"}]},status=422)
    path,r=open_r(c)
    send(c,B,"PUT",path,{**request(),"expected_revision":2},status=403)
    send(c,A,"PUT",path,{**request(),"expected_revision":1},status=409)
    send(c,SB,"POST",path+"/offers",quote(2),status=403)
    bad=quote(2);bad["lines"][0]["price_minor"]=1.5
    send(c,SA,"POST",path+"/offers",bad,status=422)
    bad=quote(2);bad["lines"][0]["qty"]=1
    send(c,SA,"POST",path+"/offers",bad,status=422)
    send(c,SA,"POST",path+"/offers",quote(2))
    r=send(c,A,"GET",path)
    o=r["offers"][0]
    send(c,A,"POST",path+"/accept",{**award(r),"confirmed":False},status=422)
    r=send(c,A,"PUT",path,{**request(),"expected_revision":3})
    assert r["request_revision"]==2 and r["offers"][0]["state"]=="STALE" and r["history"]
    send(c,A,"POST",path+"/accept",award(r,o),status=409)
    send(c,SA,"POST",path+"/offers",quote(4))
    r=send(c,A,"GET",path)
    now[0]=datetime(2026,12,31,tzinfo=timezone.utc)
    send(c,A,"POST",path+"/accept",award(r,r["offers"][-1]),status=409)
    r=send(c,A,"POST",path+"/cancel",{"expected_revision":5})
    assert r["state"]=="CANCELLED"
    send(c,SA,"POST",path+"/offers",quote(6),status=404)
    with engine.connect() as s: assert s.scalar(select(func.count()).select_from(orders))==0
def test_port_rollback(env):
    c,_,engine,ports,_=env
    path,r=open_r(c)
    send(c,SA,"POST",path+"/offers",quote(2))
    r=send(c,A,"GET",path)
    fn=ports.pop("orders.create_draft")
    send(c,A,"POST",path+"/accept",award(r),key="retry",status=503)
    assert send(c,A,"GET",path)==r
    ports["orders.create_draft"]=fn
    assert send(c,A,"POST",path+"/accept",award(r),key="retry")["state"]=="AWARDED"

def test_private_and_catalog_guards(env):
    c,_,engine,ports,_=env
    draft=send(c,A,"POST","",request())
    path="/"+draft["rfq_id"]
    for revision in [1,99]:
        send(c,B,"PUT",path,{**request(),"expected_revision":revision},status=404)
    send(c,B,"GET",path,status=404)
    assert send(c,B,"GET","?scope=own")["items"]==[]
    assert send(c,B,"GET","?scope=public")["items"]==[]
    send(c,A,"POST",path+"/publish",{"expected_revision":1})
    send(c,B,"PUT",path,{**request(),"expected_revision":99},status=403)
    fn=ports["catalog.get_offer"]
    ports["catalog.get_offer"]=lambda p,payload,s:{**fn(p,payload,s),"stock_available":1}
    send(c,SA,"POST",path+"/offers",quote(2),status=409)
    ports["catalog.get_offer"]=fn
    send(c,SA,"POST",path+"/offers",quote(2))
    r=send(c,A,"GET",path)
    send(c,SB,"POST",path+"/clarifications",{"expected_revision":3,"offer_id":r["offers"][0]["offer_id"],"text":"not my offer"},status=404)
    ports["catalog.get_offer"]=lambda p,payload,s:{**fn(p,payload,s),"revision":2}
    send(c,A,"POST",path+"/accept",award(r),status=409)
    assert send(c,A,"GET",path)==r
    with engine.connect() as s: assert s.scalar(select(func.count()).select_from(orders))==0


def test_expiry_read_projection_and_cursor(env):
    c,url,engine,ports,now=env
    path,r=open_r(c)
    send(c,SA,"POST",path+"/offers",quote(2))
    before=send(c,A,"GET",path)
    future=send(c,A,"POST","",{**request(),"deadline":"2027-01-02T00:00:00Z"})
    future=send(c,A,"POST","/"+future["rfq_id"]+"/publish",{"expected_revision":1})
    now[0]=datetime(2026,12,31,23,59,59,tzinfo=timezone.utc)
    assert {x["rfq_id"] for x in send(c,B,"GET","?scope=public")["items"]}=={r["rfq_id"],future["rfq_id"]}
    now[0]=datetime(2027,1,1,tzinfo=timezone.utc)
    for who in (A,B,SA):
        page=send(c,who,"GET","?scope=public&limit=1")
        assert [x["rfq_id"] for x in page["items"]]==[future["rfq_id"]]
        assert page["next_cursor"] is None
    own=send(c,A,"GET","?scope=own")
    expired_view=next(x for x in own["items"] if x["rfq_id"]==r["rfq_id"])
    assert expired_view=={**before,"state":"EXPIRED"}
    assert send(c,A,"GET",path)==expired_view
    assert send(c,B,"GET",path)["state"]=="EXPIRED"
    assert "offers" not in send(c,B,"GET",path)
    assert send(c,SA,"GET",path)["state"]=="EXPIRED"
    assert send(c,B,"GET","?scope=own")["items"]==[]
    principal={"is_authenticated":True,"user_id":A,"roles":["BUYER"]}
    with ports["h04.session_factory"]() as session:
        assert ports["rfq.list"](principal,{"scope":"own","limit":20},session)==own
        assert ports["rfq.list"](principal,{"scope":"public","limit":1},session)==page
    send(c,A,"POST",path+"/accept",award(before),status=409)
    with engine.connect() as s:
        assert s.scalar(select(rfqs.c.body).where(rfqs.c.id==r["rfq_id"]))==before
        assert s.scalar(select(func.count()).select_from(orders))==0
    app,engine2,_=make_app(url,now)
    try:
        with TestClient(app) as other:
            assert send(other,A,"GET",path)==expired_view
            assert send(other,B,"GET","?scope=public&limit=1")==page
    finally:
        engine2.dispose()


def test_v2_negotiated_price_snapshot_and_restart(env):
    c,url,engine,ports,now=env
    path,r=open_r(c)
    negotiated=quote(2)
    negotiated["lines"][0]["price_minor"]=10001
    negotiated["logistics_minor"]=179
    send(c,SA,"POST",path+"/offers",negotiated)
    r=send(c,A,"GET",path)
    data=award(r)
    send(c,A,"POST",path+"/accept",{**data,"quote_total_minor":1},status=422)
    send(c,B,"POST",path+"/accept",data,status=403)
    result=send(c,A,"POST",path+"/accept",data,key="v2-price")
    a=result["award"];snap=a["price_snapshot"]
    assert a["total_minor"]==20181 and a["logistics_minor"]==179
    assert a["merchandise_total_minor"]==20002 and a["pricing_bridge"]=="V2_SNAPSHOT_MATCH"
    assert snap["quote_id"]==r["offers"][0]["offer_id"] and snap["quote_revision"]==1
    assert snap["award_revision"]==result["revision"] and snap["currency"]=="MXN"
    assert snap["lines"]==[{"offer_id":"test-offer-a","qty":2,"expected_revision":1,"unit_price_minor":10001,"line_total_minor":20002}]
    assert send(c,A,"POST",path+"/accept",data,key="v2-price")==result
    send(c,A,"POST",path+"/accept",{**data,"confirmed":False},key="v2-price",status=409)
    with engine.connect() as s:
        order=s.scalar(select(orders.c.body))
        assert order["price_snapshot"]==snap and order["merchandise_total_minor"]==20002
        assert s.scalar(select(func.count()).select_from(orders))==1
    app,e2,_=make_app(url,now)
    try:
        with TestClient(app) as c2:
            assert send(c2,A,"GET",path)==result
            assert send(c2,A,"GET",path+"/fulfillment")["award"]["price_snapshot"]==snap
    finally:
        e2.dispose()


@pytest.mark.parametrize("mode",["v1","total","snapshot","currency","award"])
def test_v2_adapter_mismatch_rolls_back(env,mode):
    c,_,engine,ports,_=env
    path,_=open_r(c)
    send(c,SA,"POST",path+"/offers",quote(2))
    before=send(c,A,"GET",path)
    original=ports["orders.create_draft"]
    def wrong(p,payload,uow):
        r=original(p,payload,uow)
        if mode=="v1": return {k:r[k] for k in ("order_id","state","revision")}
        if mode=="total": return {**r,"merchandise_total_minor":r["merchandise_total_minor"]+1}
        if mode=="snapshot": return {**r,"price_snapshot":{**r["price_snapshot"],"quote_revision":99}}
        if mode=="currency": return {**r,"currency":"USD"}
        return {**r,"award_id":"wrong"}
    ports["orders.create_draft"]=wrong
    send(c,A,"POST",path+"/accept",award(before),key="v2-retry",status=503)
    assert send(c,A,"GET",path)==before
    with engine.connect() as s:
        assert s.scalar(select(func.count()).select_from(orders))==0
    ports["orders.create_draft"]=original
    assert send(c,A,"POST",path+"/accept",award(before),key="v2-retry")["state"]=="AWARDED"


def test_shared_clock_missing_fails_closed(env):
    c,_,_,ports,_=env
    path,r=open_r(c)
    fn=ports.pop("h04.clock")
    send(c,A,"GET","?scope=own",status=503)
    send(c,A,"GET",path,status=503)
    send(c,A,"POST",path+"/cancel",{"expected_revision":2},key="clock-retry",status=503)
    ports["h04.clock"]=fn
    assert send(c,A,"GET",path)==r
    assert send(c,A,"POST",path+"/cancel",{"expected_revision":2},key="clock-retry")["state"]=="CANCELLED"


def test_wire_canonical_multiline_snapshot(env):
    c,_,engine,ports,_=env
    catalog=ports["catalog.get_offer"]
    def second_catalog(p,payload,uow):
        if payload["offer_id"]=="test-offer-z":
            return {**catalog(p,{"offer_id":"test-offer-a"},uow),"offer_id":"test-offer-z"}
        return catalog(p,payload,uow)
    ports["catalog.get_offer"]=second_catalog
    req=request()
    req["lines"]=[{"requested_product_id":"z","qty":1,"spec":"Fixture Z"},req["lines"][0]]
    r=send(c,A,"POST","",req)
    path="/"+r["rfq_id"]
    r=send(c,A,"POST",path+"/publish",{"expected_revision":1})
    q=quote(2)
    q["lines"]=[{**q["lines"][0],"requested_product_id":"z","offer_id":"test-offer-z","qty":1,"price_minor":13},q["lines"][0]]
    send(c,SA,"POST",path+"/offers",q)
    before=send(c,A,"GET",path)
    assert [x["offer_id"] for x in before["offers"][0]["lines"]]==["test-offer-z","test-offer-a"]
    result=send(c,A,"POST",path+"/accept",award(before))
    snap=result["award"]["price_snapshot"]
    assert [x["offer_id"] for x in snap["lines"]]==["test-offer-a","test-offer-z"]
    assert snap["quote_total_minor"]==2*12550+13
    assert result["award"]["total_minor"]==snap["quote_total_minor"]+q["logistics_minor"]
    with engine.connect() as session:
        assert session.scalar(select(orders.c.body))["price_snapshot"]==snap


def test_wire_adapter_cannot_mutate_authoritative_snapshot(env):
    c,_,engine,ports,_=env
    path,_=open_r(c)
    send(c,SA,"POST",path+"/offers",quote(2))
    before=send(c,A,"GET",path)
    original=ports["orders.create_draft"]
    def mutating_adapter(p,payload,uow):
        result=original(p,payload,uow)
        # Preserve total and top-level values, alter a nested revision through shared input.
        payload["lines"][0]["expected_revision"]+=1
        return result
    ports["orders.create_draft"]=mutating_adapter
    send(c,A,"POST",path+"/accept",award(before),key="wire-retry",status=503)
    assert send(c,A,"GET",path)==before
    with engine.connect() as session:
        assert session.scalar(select(func.count()).select_from(orders))==0
    ports["orders.create_draft"]=original
    result=send(c,A,"POST",path+"/accept",award(before),key="wire-retry")
    assert result["award"]["price_snapshot"]["lines"][0]["expected_revision"]==1
