import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from sqlalchemy import select
from ama_h03.harness import make_app
from rio_pey_codi.ama_h03 import ledger, metadata, publications
import pytest

P="/api/ama/v1/wish"
A="test-buyer-a"
B="test-buyer-b"
O="test-operator"
def headers(actor=A,key=None):
    return {"X-H03-Test-Actor":actor,"X-H03-Test-CSRF":"test-only","Idempotency-Key":key or uuid.uuid4().hex}
def post(c,path,data,actor=A,key=None):
    return c.post(P+path,json=data,headers=headers(actor,key))
def get(c,path,actor=A):
    return c.get(P+path,headers=headers(actor))
def draft(c,**kw):
    b=dict(expected_revision=0,cart_id="test-cart-a",title="Deseo de ejemplo",story="Lectura ficticia",
           beneficiary="self",consent=True,notes={"test-offer-a":"Nota ficticia"})
    b.update(kw)
    return post(c,"/draft",b)
def publish(c):
    d=draft(c);assert d.status_code==200,d.text
    w=d.json()["wish_id"]
    p=get(c,f"/{w}/preview");assert p.status_code==200,p.text
    a=post(c,f"/{w}/publish",dict(expected_revision=p.json()["revision"],preview_token=p.json()["preview_token"],confirm=True))
    assert a.status_code==200,a.text
    return w,a.json()["revision"]
@pytest.fixture
def env(tmp_path):
    url=os.environ.get("H03_TEST_DATABASE_URL") or f"sqlite:///{tmp_path/'h03.db'}"
    app=make_app(url)
    try:
        with TestClient(app) as client:
            yield app,client,url
    finally:
        if os.environ.get("H03_TEST_DATABASE_URL"):
            metadata.drop_all(app.state.engine)
        app.state.engine.dispose()

def test_snapshot_privacy_owner_and_stale(env):
    app,c,_=env
    w,rev=publish(c)
    x=get(c,f"/{w}",B).json()
    assert x["target_minor"]==25100
    assert not {"draft","owner_id","cart_id","consent","cart_revision"} & x.keys()
    assert get(c,f"/{w}/preview",B).status_code==403
    assert post(c,f"/{w}/withdraw",{"expected_revision":rev},B).status_code==403
    d=draft(c,expected_revision=rev,story="Texto borrador no visible")
    assert d.status_code==200
    assert get(c,f"/{w}",B).json()["story"]=="Lectura ficticia"
    assert post(c,f"/{w}/withdraw",{"expected_revision":rev}).status_code==409
    p=get(c,f"/{w}/preview").json()
    q=post(c,f"/{w}/publish",dict(expected_revision=p["revision"],preview_token=p["preview_token"],confirm=True))
    assert q.status_code==200
    assert get(c,f"/{w}",B).json()["story"]=="Texto borrador no visible"
    with app.state.factory() as s:
        assert len(s.execute(select(publications)).all())==2

@pytest.mark.parametrize("story",["persona@example.invalid","Tel. 00 12 34 56 78","XXXX000101HNEXXX00","００１２３４５６７８"])
def test_pii_blocks_preview_without_echo(env,story):
    _,c,_=env
    d=draft(c,story=story).json()
    a=get(c,f"/{d['wish_id']}/preview")
    assert a.status_code==422
    assert story not in a.text
    assert get(c,f"/{d['wish_id']}",B).status_code==404

def test_ledger_replay_restart_and_withdraw(env):
    app,c,url=env
    w,rev=publish(c)
    b=dict(expected_revision=rev,amount_minor=10001,offer_id="test-offer-a")
    x=post(c,f"/{w}/review",b,B,"review")
    assert x.status_code==200,x.text
    assert post(c,f"/{w}/review",b,B,"review").json()==x.json()
    assert post(c,f"/{w}/review",{**b,"amount_minor":1},B,"review").status_code==409
    y=x.json()
    assert get(c,f"/{w}").json()["funding"]["pending_minor"]==10001
    pay=dict(expected_revision=y["revision"],contribution_id=y["contribution_id"],confirm=True)
    assert post(c,f"/{w}/pay",pay,A,"other").status_code==404
    z=post(c,f"/{w}/pay",pay,B,"pay")
    assert z.status_code==200,z.text
    assert z.json()["bank_settlement"]=="NOT_VERIFIED"
    assert post(c,f"/{w}/pay",pay,B,"pay").json()==z.json()
    assert get(c,f"/{w}/receipt/{y['contribution_id']}",A).status_code==404
    assert post(c,f"/{w}/review",dict(expected_revision=z.json()["revision"],amount_minor=15100),B).status_code==409
    pending=post(c,f"/{w}/review",dict(expected_revision=z.json()["revision"],amount_minor=1),B).json()
    a=post(c,f"/{w}/withdraw",dict(expected_revision=pending["revision"]))
    assert a.status_code==200,a.text
    assert a.json()["funding"]==dict(pending_minor=0,confirmed_minor=10001,unapplied_minor=1,has_open_case=True)
    assert get(c,f"/{w}",B).status_code==404
    assert get(c,f"/{w}/preview").status_code==409
    restarted=make_app(url)
    try:
        with TestClient(restarted) as r:
            assert get(r,"/obligations/test-cart-a").json()==a.json()["funding"]
            assert get(r,f"/{w}/receipt/{y['contribution_id']}",B).json()["amount_minor"]==10001
        with restarted.state.factory() as s:
            assert len(s.execute(select(ledger)).all())==4
    finally:
        restarted.state.engine.dispose()

def test_concurrent_reservation_no_overallocation(env):
    app,c,_=env
    w,rev=publish(c)
    body=dict(expected_revision=rev,amount_minor=20000)
    def reserve(k):
        with TestClient(app) as client:
            return post(client,f"/{w}/review",body,B,k).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes=sorted(pool.map(reserve,["r1","r2"]))
    assert codes==[200,409]
    assert get(c,f"/{w}").json()["funding"]["pending_minor"]==20000

def test_report_moderation_and_guest(env):
    _,c,_=env
    w,rev=publish(c)
    assert c.get(P+f"/{w}").status_code==200
    assert c.post(P+f"/{w}/review",json={"expected_revision":rev,"amount_minor":1},headers={"X-H03-Test-CSRF":"test-only","Idempotency-Key":"guest"}).status_code==401
    assert c.post(P+f"/{w}/report",json={"expected_revision":rev,"reason":"PRIVACY"},headers={"X-H03-Test-Actor":B}).status_code==403
    a=post(c,f"/{w}/report",dict(expected_revision=rev,reason="PRIVACY"),B).json()
    b=dict(expected_revision=a["revision"],case_id=a["case_id"],decision="WITHDRAW")
    assert post(c,f"/{w}/moderate",b,B).status_code==403
    assert post(c,f"/{w}/moderate",b,O).status_code==200
    assert get(c,f"/{w}",B).status_code==404

def test_catalog_revision_and_unfunded_republish(env):
    app,c,_=env
    w,rev=publish(c)
    app.state.fixture["offers"][0]["revision"]=2
    assert post(c,f"/{w}/review",dict(expected_revision=rev,amount_minor=1),B).status_code==409
    app.state.fixture["offers"][0]["revision"]=1
    a=post(c,f"/{w}/withdraw",dict(expected_revision=rev)).json()
    p=get(c,f"/{w}/preview").json()
    assert p["revision"]==a["revision"]
    assert post(c,f"/{w}/publish",dict(expected_revision=p["revision"],preview_token=p["preview_token"],confirm=True)).status_code==200
