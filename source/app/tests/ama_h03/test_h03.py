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


# R005: CONTRACT.v2.json at d7494df971da9eb5e26632020b34d9dc8785531f.
# Test the actual exported v1-compatible ports, without another worker or a live adapter.
def test_v2_caller_owned_uow_read_your_writes_rollback_and_no_fallback(env):
    from fastapi import HTTPException
    from sqlalchemy import insert,update
    from rio_pey_codi.ama_h03 import build_read_ports,wishes
    app,c,_=env
    w,rev=publish(c)
    owner={"user_id":A,"is_authenticated":True,"roles":["BUYER"]}
    other={"user_id":B,"is_authenticated":True,"roles":["BUYER"]}
    guest={"user_id":None,"is_authenticated":False,"roles":[]}
    def forbidden_factory(*args,**kwargs):
        raise AssertionError("exports must never create a session")
    ports=build_read_ports(session_factory=forbidden_factory)
    ob,ls=ports["wishes.obligations"],ports["wishes.list"]
    for fn,payload in [(ob,{"cart_id":"test-cart-a"}),(ls,{"scope":"public"})]:
        with pytest.raises(HTTPException) as ex:
            fn(owner,payload,None)
        assert ex.value.status_code==503 and ex.value.detail=="caller_transaction_required"
    with app.state.factory() as s:
        tx=s.begin()
        s.execute(insert(ledger).values(id=uuid.uuid4().hex,wish_id=w,contribution_id="fixture-uncommitted",
            actor_id=B,offer_id="test-offer-a",kind="RESERVED",amount_minor=17,created_at="2026-12-15T00:00:00+00:00"))
        s.execute(update(wishes).where(wishes.c.id==w).values(state="PRIVATE",revision=rev+1))
        assert ob(owner,{"cart_id":"test-cart-a"},s)["pending_minor"]==17
        assert ls(guest,{"scope":"public"},s)=={"items":[],"next_cursor":None}
        assert ls(owner,{"scope":"own"},s)["items"][0]["revision"]==rev+1
        assert ls(other,{"scope":"own"},s)=={"items":[],"next_cursor":None}
        with pytest.raises(HTTPException) as ex:
            ob(other,{"cart_id":"test-cart-a"},s)
        assert ex.value.status_code==404
        with pytest.raises(HTTPException) as ex:
            ls(guest,{"scope":"own"},s)
        assert ex.value.status_code==401
        assert s.get_transaction() is tx and tx.is_active
        tx.rollback()
    with app.state.factory() as s:
        assert ob(owner,{"cart_id":"test-cart-a"},s)["pending_minor"]==0
        assert ls(guest,{"scope":"public"},s)["items"][0]["wish_id"]==w
        assert ls(owner,{"scope":"own"},s)["items"][0]["revision"]==rev
        assert s.execute(select(ledger)).all()==[]
    assert get(c,f"/{w}",B).status_code==200

@pytest.mark.parametrize("changes,reason",[
    ({"story":"   "},"explicit_consent_and_story_required"),
    ({"title":"   "},"explicit_consent_and_story_required"),
    ({"consent":False},"explicit_consent_and_story_required"),
    ({"notes":{"fixture-unknown-offer":"Nota ficticia"}},"invalid_lines_or_notes"),
])
def test_invalid_publication_fields_remain_private(env,changes,reason):
    app,c,_=env
    d=draft(c,**changes)
    assert d.status_code==200,d.text
    w=d.json()["wish_id"]
    p=get(c,f"/{w}/preview")
    assert p.status_code==422 and p.json()["detail"]==reason
    q=post(c,f"/{w}/publish",{"expected_revision":d.json()["revision"],"preview_token":"not-issued","confirm":True})
    assert q.status_code==422 and q.json()["detail"]==reason
    assert get(c,f"/{w}",B).status_code==404
    with app.state.factory() as s:
        assert s.execute(select(publications)).all()==[]
        assert s.execute(select(ledger)).all()==[]

def test_beneficiary_change_requires_reattestation_and_preview_revision(env):
    app,c,_=env
    d=draft(c).json()
    w=d["wish_id"]; rev=d["revision"]
    old=get(c,f"/{w}/preview").json()
    a=draft(c,expected_revision=rev,beneficiary="other",consent=True)
    assert a.status_code==409 and a.json()["detail"]=="change_beneficiary_then_reattest"
    a=draft(c,expected_revision=rev,beneficiary="other",consent=False)
    assert a.status_code==200,a.text
    rev=a.json()["revision"]
    assert get(c,f"/{w}/preview").status_code==422
    a=draft(c,expected_revision=rev,beneficiary="other",consent=True)
    assert a.status_code==200,a.text
    rev=a.json()["revision"]
    p=get(c,f"/{w}/preview").json()
    assert p["snapshot"]["beneficiary"]=="other"
    assert p["snapshot"]["lines"][0]["note"]=="Nota ficticia"
    for revision,token,reason in [(old["revision"],old["preview_token"],"stale_revision"),
        (rev,old["preview_token"],"preview_changed"),(rev,"forged","preview_changed")]:
        q=post(c,f"/{w}/publish",{"expected_revision":revision,"preview_token":token,"confirm":True})
        assert q.status_code==409 and q.json()["detail"]==reason
    q=post(c,f"/{w}/publish",{"expected_revision":rev,"preview_token":p["preview_token"],"confirm":True},B)
    assert q.status_code==403
    with app.state.factory() as s:
        assert s.execute(select(publications)).all()==[]
        assert s.execute(select(ledger)).all()==[]
    q=post(c,f"/{w}/publish",{"expected_revision":rev,"preview_token":p["preview_token"],"confirm":True})
    assert q.status_code==200,q.text
    x=get(c,f"/{w}",B).json()
    assert x["beneficiary"]=="other" and x["lines"][0]["note"]=="Nota ficticia"
    assert not {"owner_id","consent","draft","cart_id"} & x.keys()

def test_catalog_change_between_preview_and_publish_denies_old_snapshot(env):
    app,c,_=env
    d=draft(c).json(); w=d["wish_id"]
    p=get(c,f"/{w}/preview").json()
    app.state.fixture["offers"][0]["price_minor"]+=1
    q=post(c,f"/{w}/publish",{"expected_revision":p["revision"],"preview_token":p["preview_token"],"confirm":True})
    assert q.status_code==409 and q.json()["detail"]=="preview_changed"
    assert get(c,f"/{w}",B).status_code==404
    with app.state.factory() as s:
        assert s.execute(select(publications)).all()==[]
        assert s.execute(select(ledger)).all()==[]
    fresh=get(c,f"/{w}/preview").json()
    assert fresh["snapshot"]["target_minor"]==p["snapshot"]["target_minor"]+2
    q=post(c,f"/{w}/publish",{"expected_revision":fresh["revision"],"preview_token":fresh["preview_token"],"confirm":True})
    assert q.status_code==200,q.text


# R006: focused coverage for the four remaining partial nodes. No new app flow.
def test_public_search_positive_selective_and_no_private_draft_match(env):
    from sqlalchemy import insert
    from rio_pey_codi.ama_h03 import wishes
    app,c,_=env
    w,rev=publish(c)
    d=draft(c,expected_revision=rev,story="Borrador sintetico reservado")
    assert d.status_code==200,d.text
    with app.state.factory.begin() as s:
        row=s.execute(select(wishes).where(wishes.c.id==w)).mappings().one()
        pub=s.execute(select(publications).where(publications.c.wish_id==w)).mappings().one()
        wid=uuid.uuid4().hex; pid=uuid.uuid4().hex
        snap={**pub["snapshot"],"wish_id":wid,"story":"Proyecto de lectura de ejemplo"}
        s.execute(insert(publications).values(id=pid,wish_id=wid,snapshot=snap))
        s.execute(insert(wishes).values(id=wid,cart_id="synthetic-search-cart",owner_id=row["owner_id"],revision=1,
            state="PUBLISHED_TEST",draft=row["draft"],publication_id=pid))
    for q,expected in [("LECTURA%20FICTICIA",[w]),("proyecto%20de%20lectura",[wid]),("Borrador%20sintetico",[])]:
        a=get(c,"/list?query="+q,B)
        assert a.status_code==200,a.text
        assert [x["wish_id"] for x in a.json()["items"]]==expected
        assert "Borrador sintetico reservado" not in a.text

def test_fixture_multi_line_exact_reservation_limit_and_replay(env):
    from rio_pey_codi.ama_h03 import contributions
    app,c,_=env
    app.state.fixture["cart"]["lines"].append({"offer_id":"test-offer-b","qty":1,"expected_revision":1})
    w,rev=publish(c)
    assert get(c,f"/{w}",B).json()["target_minor"]==34100
    # Only synthetic reservation; deliberately never invoke the payment endpoint.
    for amount,offer in [(34101,None),(9001,"test-offer-b")]:
        a=post(c,f"/{w}/review",{"expected_revision":rev,"amount_minor":amount,"offer_id":offer},B)
        assert a.status_code==409 and a.json()["detail"]=="insufficient_available_balance"
    with app.state.factory() as s:
        assert s.execute(select(ledger)).all()==[]
        assert s.execute(select(contributions)).all()==[]
    body={"expected_revision":rev,"amount_minor":34100}
    a=post(c,f"/{w}/review",body,B,"fixture-exact-limit")
    assert a.status_code==200,a.text
    x=a.json()
    assert x["allocation"]=={"test-offer-a":25100,"test-offer-b":9000}
    assert x["state"]=="PENDING" and x["mode"]=="SIMULATED_ONLY"
    assert post(c,f"/{w}/review",body,B,"fixture-exact-limit").json()==x
    assert post(c,f"/{w}/review",{"expected_revision":x["revision"],"amount_minor":1},B).status_code==409
    with app.state.factory() as s:
        rows=s.execute(select(ledger)).mappings().all()
        assert len(rows)==2 and {z["kind"] for z in rows}=={"RESERVED"}
        assert sum(z["amount_minor"] for z in rows)==34100
    a=post(c,f"/{w}/withdraw",{"expected_revision":x["revision"]})
    assert a.status_code==200,a.text
    assert a.json()["funding"]=={"pending_minor":0,"confirmed_minor":0,"unapplied_minor":34100,"has_open_case":True}

def test_operator_dismiss_cases_roles_and_replay(env):
    from rio_pey_codi.ama_h03 import cases
    app,c,_=env
    w,rev=publish(c)
    a=post(c,f"/{w}/report",{"expected_revision":rev,"reason":"OTHER"},B)
    assert a.status_code==200,a.text
    x=a.json()
    assert get(c,"/ops/cases",B).status_code==403
    q=get(c,"/ops/cases",O)
    assert q.status_code==200 and q.json()["items"][0]["id"]==x["case_id"]
    assert q.json()["items"][0]["state"]=="OPEN"
    body={"expected_revision":x["revision"],"case_id":x["case_id"],"decision":"DISMISS"}
    assert post(c,f"/{w}/moderate",body,A).status_code==403
    q=post(c,f"/{w}/moderate",body,O,"dismiss-test")
    assert q.status_code==200,q.text
    assert post(c,f"/{w}/moderate",body,O,"dismiss-test").json()==q.json()
    assert post(c,f"/{w}/moderate",{**body,"decision":"WITHDRAW"},O,"dismiss-test").status_code==409
    assert post(c,f"/{w}/moderate",{**body,"expected_revision":q.json()["revision"]},O).status_code==409
    detail=get(c,f"/{w}",B).json()
    assert detail["state"]=="PUBLISHED_TEST" and detail["funding"]["has_open_case"] is False
    with app.state.factory() as s:
        rows=s.execute(select(cases)).mappings().all()
        assert len(rows)==1 and rows[0]["state"]=="DISMISS"
        assert s.execute(select(ledger)).all()==[]

def test_reconcile_foreign_order_denied_and_return_stays_hold(env):
    from sqlalchemy import insert
    from rio_pey_codi.ama_h03 import contributions,cases,excess_movements
    app,c,_=env
    w,rev=publish(c)
    # Seed a historical synthetic fixture; do not call a money or settlement route.
    cid=uuid.uuid4().hex; case_id=uuid.uuid4().hex
    with app.state.factory.begin() as s:
        pub=s.execute(select(publications).where(publications.c.wish_id==w)).mappings().one()
        s.execute(insert(contributions).values(id=cid,wish_id=w,actor_id=B,publication_id=pub["id"],
            amount_minor=100,allocation={"test-offer-a":100},state="CONFIRMED",simulation_id="sim-fixture-only"))
        s.execute(insert(excess_movements).values(movement_id="sim-return-fixture",wish_id=w,source_contribution_id=cid,
            case_id=case_id,amount_minor=25))
        s.execute(insert(cases).values(id=case_id,wish_id=w,kind="EXCESS",state="OPEN",
            detail={"amount_minor":25,"decision":"HOLD","policy":"R005A.DELTA06"}))
        for kind,amount in [("RESERVED",100),("CONFIRMED",100),("EXCESS_UNAPPLIED",25)]:
            s.execute(insert(ledger).values(id=uuid.uuid4().hex,wish_id=w,contribution_id=cid,actor_id=B,
                offer_id="test-offer-a",kind=kind,amount_minor=amount,created_at="2026-12-15T00:00:00+00:00"))
        before=[dict(x) for x in s.execute(select(ledger).order_by(ledger.c.id)).mappings()]
    assert get(c,f"/{w}/reconcile?order_id=test-order-a",B).status_code==403
    q=get(c,f"/{w}/reconcile?order_id=test-order-a",A)
    assert q.status_code==200 and q.json()["execution"]=="DENY_REAL"
    assert q.json()["order"]=={"order_id":"test-order-a","state":"DRAFT","revision":1}
    assert q.json()["funding"]=={"pending_minor":0,"confirmed_minor":100,"unapplied_minor":25,"has_open_case":True}
    app.state.fixture["order"]["owner_id"]=B
    assert get(c,f"/{w}/reconcile?order_id=test-order-a",A).status_code==404
    body={"expected_revision":rev,"case_id":case_id,"decision":"RETURN_REQUESTED","amount_minor":25,"consent":True}
    assert post(c,f"/{w}/excess-review",body,A).status_code==403
    assert post(c,f"/{w}/excess-review",{**body,"consent":False},B).status_code==422
    q=post(c,f"/{w}/excess-review",body,B,"return-hold")
    assert q.status_code==200,q.text
    assert q.json()["review"]["execution"]=="HOLD"
    assert q.json()["review"]["bank_settlement"]=="NOT_VERIFIED"
    assert post(c,f"/{w}/excess-review",body,B,"return-hold").json()==q.json()
    with app.state.factory() as s:
        assert [dict(x) for x in s.execute(select(ledger).order_by(ledger.c.id)).mappings()]==before
        row=s.execute(select(cases).where(cases.c.id==case_id)).mappings().one()
        assert row["state"]=="OPEN" and row["detail"]["execution"]=="HOLD"


# R007: operator-owned discovery; no writes from public reads/export.
def test_remediation_queue_review_correction_revalidate_restart(env):
    from sqlalchemy import update
    from rio_pey_codi.ama_h03 import remediation,wishes,build_read_ports
    app,c,url=env
    w,rev=publish(c)
    secret="Texto sintetico no revisado para cola"
    with app.state.factory.begin() as s:
        old=s.execute(select(publications).where(publications.c.wish_id==w)).mappings().one()
        s.execute(update(publications).where(publications.c.id==old["id"]).values(snapshot={**old["snapshot"],"story":secret}))
    assert get(c,"/list",B).json()["items"]==[]
    with app.state.factory() as s:
        assert build_read_ports(session_factory=app.state.factory)["wishes.list"]({},{"scope":"public"},s)["items"]==[]
        assert s.execute(select(remediation)).all()==[]
    assert get(c,"/ops/remediation",B).status_code==403
    assert post(c,"/ops/remediation/scan",{},B).status_code==403
    assert post(c,"/ops/remediation/scan",{},O,"scan").json()["created"]==1
    assert post(c,"/ops/remediation/scan",{},O,"scan").json()["created"]==1
    assert post(c,"/ops/remediation/scan",{},O,"scan2").json()["created"]==0
    q=get(c,"/ops/remediation",O)
    assert q.status_code==200 and secret not in q.text
    row=q.json()["items"][0]; rid=row["id"]
    assert row["state"]=="OPEN" and row["reason"]=="privacy_review_required"
    assert get(c,f"/{w}/remediation",B).status_code==403
    assert get(c,f"/{w}/remediation",A).json()["items"]==[row]
    review=f"/{w}/remediation/{rid}/review"; revalidate=f"/{w}/remediation/{rid}/revalidate"
    assert post(c,review,{"expected_revision":rev},A).status_code==403
    assert post(c,revalidate,{"expected_revision":rev},A).status_code==409
    x=post(c,review,{"expected_revision":rev},O,"review")
    assert x.status_code==200,x.text
    assert post(c,review,{"expected_revision":rev},O,"review").json()==x.json()
    assert post(c,f"/{'0'*32}/remediation/{rid}/review",{"expected_revision":rev},O,"review").status_code==404
    n=x.json()["revision"]
    assert post(c,revalidate,{"expected_revision":n},B).status_code==403
    assert post(c,revalidate,{"expected_revision":n},A).status_code==409
    d=draft(c,expected_revision=n,story="Proyecto de lectura de ejemplo").json()
    n2=d["revision"]
    p=get(c,f"/{w}/preview").json()
    assert post(c,f"/{w}/publish",dict(expected_revision=n2,preview_token=p["preview_token"],confirm=True)).status_code==409
    assert post(c,revalidate,{"expected_revision":n},A).status_code==409
    restarted=make_app(url)
    try:
        with TestClient(restarted) as rc:
            assert get(rc,f"/{w}/remediation",A).json()["items"][0]["state"]=="CORRECTED"
            v=post(rc,revalidate,{"expected_revision":n2},A,"revalidate")
            assert v.status_code==200,v.text
            assert post(rc,revalidate,{"expected_revision":n2},A,"revalidate").json()==v.json()
            assert get(rc,f"/{w}",B).status_code==404
            assert get(rc,"/list",B).json()["items"]==[]
            p=get(rc,f"/{w}/preview").json()
            assert post(rc,f"/{w}/publish",dict(expected_revision=p["revision"],preview_token=p["preview_token"],confirm=True)).status_code==200
            assert get(rc,f"/{w}",B).json()["story"]=="Proyecto de lectura de ejemplo"
        with restarted.state.factory() as s:
            assert len(s.execute(select(publications)).all())==2
            assert s.execute(select(ledger)).all()==[]
            assert s.execute(select(remediation.c.state)).scalar_one()=="RESOLVED"
    finally:
        restarted.state.engine.dispose()

def test_remediation_funded_case_holds_without_ledger_change(env):
    from sqlalchemy import update
    from rio_pey_codi.ama_h03 import remediation
    app,c,_=env
    w,rev=publish(c)
    reserved=post(c,f"/{w}/review",{"expected_revision":rev,"amount_minor":1},B).json()
    with app.state.factory.begin() as s:
        old=s.execute(select(publications).where(publications.c.wish_id==w)).mappings().one()
        s.execute(update(publications).where(publications.c.id==old["id"]).values(snapshot={**old["snapshot"],"story":"Texto sintetico no aprobado"}))
        before=[dict(x) for x in s.execute(select(ledger)).mappings()]
    assert post(c,"/ops/remediation/scan",{},O).json()["created"]==1
    rid=get(c,"/ops/remediation",O).json()["items"][0]["id"]
    x=post(c,f"/{w}/remediation/{rid}/review",{"expected_revision":reserved["revision"]},O).json()
    d=draft(c,expected_revision=x["revision"],story="Proyecto de lectura de ejemplo").json()
    v=post(c,f"/{w}/remediation/{rid}/revalidate",{"expected_revision":d["revision"]},A)
    assert v.status_code==409 and v.json()["detail"]=="obligations_require_reconciliation"
    with app.state.factory() as s:
        assert [dict(x) for x in s.execute(select(ledger)).mappings()]==before
        assert s.execute(select(remediation.c.state)).scalar_one()=="CORRECTED"


def test_remediation_missing_publication_scan_race_and_invalid_correction(env):
    from sqlalchemy import update
    from rio_pey_codi.ama_h03 import remediation,wishes
    app,c,_=env
    w,rev=publish(c)
    with app.state.factory.begin() as s:
        s.execute(update(wishes).where(wishes.c.id==w).values(publication_id=None))
    assert get(c,f"/{w}",B).status_code==503
    def scan(key):
        with TestClient(app) as cc:
            q=post(cc,"/ops/remediation/scan",{},O,key)
            assert q.status_code==200,q.text
            return q.json()["created"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(scan,["scan-a","scan-b"]))==[0,1]
    row=get(c,"/ops/remediation",O).json()["items"][0]
    assert row["reason"]=="publication_missing"
    rid=row["id"]
    rv=post(c,f"/{w}/remediation/{rid}/review",{"expected_revision":rev},O).json()["revision"]
    corrected=draft(c,expected_revision=rv,story="Texto sintetico no autorizado").json()["revision"]
    q=post(c,f"/{w}/remediation/{rid}/revalidate",{"expected_revision":corrected},A)
    assert q.status_code==409 and q.json()["detail"]=="privacy_review_required"
    with app.state.factory() as s:
        assert s.execute(select(remediation.c.state)).scalar_one()=="CORRECTED"
        assert s.execute(select(wishes.c.state)).scalar_one()=="PUBLISHED_TEST"
        assert s.execute(select(ledger)).all()==[]

def test_direct_remediation_migration_pg():
    """Real SQL 001 -> 002 -> guarded down -> reapply; distinct schema, fixed CI DSN only."""
    from pathlib import Path
    import psycopg
    from psycopg import sql
    url=os.environ.get("H03_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PG fixture only; direct migration is not SQLite")
    assert url=="postgresql+psycopg://h03:h03_fixture_only@127.0.0.1:5432/h03_test", "non-fixture DSN denied"
    schema="h03_migration_"+uuid.uuid4().hex
    folder=Path(__file__).resolve().parents[4]/"ama/parallel/r001/h03/migrations"
    conn=psycopg.connect("postgresql://h03:h03_fixture_only@127.0.0.1:5432/h03_test",autocommit=True)
    try:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        assert conn.execute("SELECT current_schema()").fetchone()==(schema,)
        conn.execute((folder/"001_postgres.sql").read_text())
        conn.execute("INSERT INTO ama_h03_wishes VALUES ('fixture-wish','fixture-cart','fixture-owner',1,'PRIVATE','{}',NULL)")
        conn.execute("INSERT INTO ama_h03_ledger VALUES ('l','fixture-wish','c','fixture-owner','o','PENDING',1,'fixture')")
        baseline=conn.execute("SELECT * FROM ama_h03_wishes").fetchall(),conn.execute("SELECT * FROM ama_h03_ledger").fetchall()
        up=(folder/"002_remediation_postgres.sql").read_text()
        down=(folder/"002_remediation_postgres_down.sql").read_text()
        assert conn.execute("SELECT to_regclass('ama_h03_remediation')").fetchone()==(None,)
        conn.execute(up)
        columns=conn.execute("SELECT column_name,is_nullable FROM information_schema.columns WHERE table_schema=%s AND table_name='ama_h03_remediation' ORDER BY ordinal_position",(schema,)).fetchall()
        assert columns==[(k,"NO") for k in ("id","wish_id","publication_ref","reason","state")]+[(k,"YES") for k in ("reviewed_revision","corrected_revision","resolved_revision")]
        conn.execute(down)
        assert conn.execute("SELECT to_regclass('ama_h03_remediation')").fetchone()==(None,)
        conn.execute(up)
        conn.execute("INSERT INTO ama_h03_remediation(id,wish_id,publication_ref,reason,state) VALUES ('r','fixture-wish','ref','publication_missing','OPEN')")
        with pytest.raises(psycopg.errors.RaiseException,match="remediation_evidence_retained"):
            conn.execute(down)
        conn.execute("ROLLBACK")
        assert conn.execute("SELECT state FROM ama_h03_remediation").fetchall()==[("OPEN",)]
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute("INSERT INTO ama_h03_remediation(id,wish_id,publication_ref,reason,state) VALUES ('r','fixture-wish','ref','publication_missing','OPEN')")
        with pytest.raises(psycopg.errors.RaiseException,match="append_only"):
            conn.execute("UPDATE ama_h03_ledger SET amount_minor=2")
        assert (conn.execute("SELECT * FROM ama_h03_wishes").fetchall(),conn.execute("SELECT * FROM ama_h03_ledger").fetchall())==baseline
    finally:
        conn.execute("ROLLBACK")
        conn.execute("RESET search_path")
        conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        conn.close()
