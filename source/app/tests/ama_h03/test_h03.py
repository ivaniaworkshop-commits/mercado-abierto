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


@pytest.mark.parametrize("changes", [
    {"title": "Nombre Sintetico Ejemplo"},
    {"story": "Vivo junto a la plaza ficticia"},
    {"notes": {"test-offer-a": "Persona de ejemplo"}},
])
def test_unreviewed_free_text_remains_private(env,changes):
    app,c,_=env
    d=draft(c,**changes)
    assert d.status_code==200,d.text
    w=d.json()["wish_id"]
    p=get(c,f"/{w}/preview")
    assert p.status_code==200,p.text  # Owner-only, not public approval.
    q=post(c,f"/{w}/publish",dict(expected_revision=p.json()["revision"],
        preview_token=p.json()["preview_token"],confirm=True))
    assert q.status_code==409 and q.json()["detail"]=="privacy_review_required"
    assert get(c,f"/{w}",B).status_code==404
    assert get(c,"/list",B).json()["items"]==[]
    assert get(c,"/list?scope=own",A).json()["items"][0]["draft"] is not None
    with app.state.factory() as s:
        assert s.execute(select(publications)).all()==[]
        assert s.execute(select(ledger)).all()==[]

def test_unreviewed_catalog_name_blocks_publication(env):
    app,c,_=env
    app.state.fixture["offers"][0]["name"]="Nombre de ejemplo no revisado"
    w=draft(c).json()["wish_id"]
    p=get(c,f"/{w}/preview").json()
    q=post(c,f"/{w}/publish",dict(expected_revision=p["revision"],preview_token=p["preview_token"],confirm=True))
    assert q.status_code==409 and q.json()["detail"]=="privacy_review_required"
    assert get(c,f"/{w}",B).status_code==404

def test_legacy_unreviewed_snapshot_denied_on_http_and_export(env,caplog):
    from sqlalchemy import update
    from rio_pey_codi.ama_h03 import build_read_ports
    app,c,_=env
    w,rev=publish(c)
    secret="Texto sintetico anterior no revisado"
    with app.state.factory.begin() as s:
        old=s.execute(select(publications).where(publications.c.wish_id==w)).mappings().one()
        s.execute(update(publications).where(publications.c.id==old["id"]).values(snapshot={**old["snapshot"],"story":secret}))
    q=get(c,f"/{w}",B)
    assert q.status_code==409 and secret not in q.text
    q=get(c,"/list",B)
    assert q.status_code==200 and q.json()["items"]==[] and secret not in q.text
    q=post(c,f"/{w}/review",dict(expected_revision=rev,amount_minor=100),B)
    assert q.status_code==409 and secret not in q.text
    with app.state.factory() as s:
        ports=build_read_ports(session_factory=app.state.factory)
        result=ports["wishes.list"]({"user_id":B,"is_authenticated":True},{"scope":"public"},s)
        assert result=={"items":[],"next_cursor":None}
        assert s.execute(select(ledger)).all()==[]
    assert "h03_public_snapshot_excluded" in caplog.text
    assert secret not in caplog.text
    assert post(c,f"/{w}/withdraw",dict(expected_revision=rev)).status_code==200

def test_public_list_filters_before_pagination_on_both_surfaces(env,caplog):
    from sqlalchemy import insert
    from rio_pey_codi.ama_h03 import build_read_ports,wishes
    app,c,_=env
    original,_=publish(c)
    secret="Texto sintetico que debe quedar excluido"
    with app.state.factory.begin() as s:
        w=s.execute(select(wishes).where(wishes.c.id==original)).mappings().one()
        p=s.execute(select(publications).where(publications.c.wish_id==original)).mappings().one()
        # Deterministic order: invalid before, between, and after valid records.
        # Also reject a missing publication, mismatched linkage, and malformed JSON.
        for n,kind in enumerate(["text","missing","valid","wrong_wish","valid","malformed","wrong_link"],1):
            wid=f"{n:032x}"; pid=f"{n+100:032x}"
            snap={**p["snapshot"],"wish_id":wid}
            if kind=="text":snap["story"]=secret
            if kind=="wrong_wish":snap["wish_id"]=original
            if kind=="malformed":snap=[secret]
            if kind!="missing":
                s.execute(insert(publications).values(id=pid,wish_id=original if kind=="wrong_link" else wid,snapshot=snap))
            s.execute(insert(wishes).values(id=wid,cart_id=f"synthetic-cart-{n}",owner_id=w["owner_id"],revision=1,
                state="PUBLISHED_TEST",draft=w["draft"],publication_id=pid))
    expected=sorted([original,f"{3:032x}",f"{5:032x}"])
    principal={"user_id":B,"is_authenticated":True}
    def walk(fetch):
        seen=[];cursor=None
        for _ in range(4):
            out=fetch(cursor)
            assert secret not in str(out)
            seen.extend(x["wish_id"] for x in out["items"])
            assert len(out["items"])==1
            nxt=out["next_cursor"]
            if nxt is None:break
            assert nxt==seen[-1] and (cursor is None or nxt>cursor)
            cursor=nxt
        assert seen==expected
    def http(cursor):
        q=get(c,"/list?limit=1"+("&cursor="+cursor if cursor else ""),B)
        assert q.status_code==200,q.text
        return q.json()
    walk(http)
    with app.state.factory() as s:
        port=build_read_ports(session_factory=app.state.factory)["wishes.list"]
        walk(lambda cursor:port(principal,{"scope":"public","limit":1,"cursor":cursor},s))
    assert get(c,"/list?query=Texto%20sintetico",B).json()["items"]==[]
    assert get(c,f"/{1:032x}",B).status_code==409
    assert get(c,f"/{2:032x}",B).status_code==503
    assert get(c,f"/{6:032x}",B).status_code==409
    assert get(c,f"/{7:032x}",B).status_code==503
    assert "privacy_review_required" in caplog.text and "publication_missing" in caplog.text
    assert secret not in caplog.text
