import uuid
from fastapi.testclient import TestClient
from sqlalchemy import update, select
from rio_pey_codi.models import SessionRow, User
from rio_pey_codi.identity import now
from harness import make_app

P = "/api/ama/v1/account"
PASSWORD = "fixture-only-passphrase"
NEW_PASSWORD = "fixture-recovery-passphrase"

def request_signup(client, email):
    return client.post("/v1/auth/signup", json={"email":email,"password":PASSWORD,
        "business_name":"Negocio ficticio "+email[0]})

def token(mail, email, kind="verify"):
    return next(m["token"] for m in reversed(mail.outbox) if m["email"]==email and m["kind"]==kind)

def signup(client, mail, email):
    assert request_signup(client,email).status_code==201
    verify=client.post("/v1/auth/verify-email",json={"token":token(mail,email)})
    assert verify.status_code==200, verify.text
    return verify.json()

def headers(session, key=None):
    return {"X-CSRF-Token":session["csrf_token"],"Idempotency-Key":key or uuid.uuid4().hex}

def test_identity_privacy_csrf_replay_restart(tmp_path):
    db=tmp_path/"h05.sqlite"
    app,sessions,mail,grants,ports=make_app(db)
    with TestClient(app) as a, TestClient(app) as b:
        assert a.get(P+"/profile").status_code==401
        assert a.get(P+"/help").status_code==200
        assert request_signup(a,"a@example.com").status_code==201
        assert a.post("/v1/auth/login",json={"email":"a@example.com","password":PASSWORD}).status_code==403
        t=token(mail,"a@example.com")
        v=a.post("/v1/auth/verify-email",json={"token":t})
        assert v.status_code==200
        sa=v.json()
        assert a.post("/v1/auth/verify-email",json={"token":t}).status_code==400
        sb=signup(b,mail,"b@example.com")
        pa=a.get(P+"/profile").json()
        pb=b.get(P+"/profile").json()
        assert pa["user_id"]!=pb["user_id"]
        assert pa["memberships"][0]["id"]!=pb["memberships"][0]["id"]
        assert pa["roles"]==["BUYER"] and pa["merchant_ids"]==[]
        assert a.get(P+"/principal",headers={"X-User-Id":pb["user_id"],"X-Roles":"OPERATOR"}).json()["user_id"]==pa["user_id"]
        assert a.get(P+"/ops").status_code==403
        assert a.get(P+"/orders").json()["items"][0]["order_id"]=="test-order-a"
        assert b.get(P+"/orders").json()["items"]==[]
        assert b.get(P+"/orders/test-order-a").status_code==404
        assert a.get(P+"/orders/test-order-a").status_code==200
        for route in ["carts","wishes","rfqs"]:
            assert len(a.get(P+"/"+route).json()["items"])==1
            assert b.get(P+"/"+route).json()["items"]==[]
        payload={"label":"Casa ficticia","destination":"TEST-ZONA-A"}
        assert a.post(P+"/addresses",json=payload).status_code==403
        assert b.post(P+"/addresses",json=payload,headers=headers(sa)).status_code==403
        assert a.post(P+"/addresses",json={**payload,"owner_id":pb["user_id"]},headers=headers(sa)).status_code==422
        h=headers(sa,"stable-create")
        first=a.post(P+"/addresses",json=payload,headers=h)
        assert first.status_code==200, first.text
        row=first.json()
        assert a.post(P+"/addresses",json=payload,headers=h).json()==row
        assert a.post(P+"/addresses",json={**payload,"label":"Otro"},headers=h).status_code==409
        assert b.get(P+"/addresses").json()["items"]==[]
        path=P+"/addresses/"+row["address_id"]
        change={**payload,"expected_revision":1,"label":"Nueva etiqueta"}
        assert b.put(path,json=change,headers=headers(sb)).status_code==404
        assert a.put(path,json=change,headers=headers(sa)).json()["revision"]==2
        assert a.put(path,json=change,headers=headers(sa)).status_code==409
        extra=a.post(P+"/addresses",json={**payload,"label":"Eliminar"},headers=headers(sa)).json()
        extra_path=P+"/addresses/"+extra["address_id"]
        assert b.request("DELETE",extra_path,json={"expected_revision":1},headers=headers(sb)).status_code==404
        assert a.request("DELETE",extra_path,json={"expected_revision":2},headers=headers(sa)).status_code==409
        deletion=headers(sa,"delete-stable")
        assert a.request("DELETE",extra_path,json={"expected_revision":1},headers=deletion).json()["state"]=="DELETED"
        assert a.request("DELETE",extra_path,json={"expected_revision":1},headers=deletion).json()["state"]=="DELETED"
        assert len(a.get(P+"/addresses").json()["items"])==1
        assert a.get(P+"/profile").headers["cache-control"]=="no-store"
        assert a.post(P+"/return",json={"target":"https://example.com"},headers=headers(sa)).status_code==422
        assert b.post(P+"/return",json={"target":"CART","cart_id":"test-cart-a"},headers=headers(sb)).status_code==404
        assert a.post(P+"/return",json={"target":"DELIVERY","cart_id":"test-cart-a"},headers=headers(sa)).json()["auto_execute"] is False
        saved=a.post(P+"/support",json={"category":"PRIVACY","message":"Caso sintético"},headers=headers(sa))
        assert saved.status_code==200
        assert b.get(P+"/support").json()["items"]==[]
        assert a.get(P+"/support").json()["items"][0]["ticket_id"]==saved.json()["ticket_id"]
        # Explicit grant; does not inherit operator.
        grants[pa["user_id"]]={"seller_merchant_ids":[pa["memberships"][0]["id"],pb["memberships"][0]["id"]]}
        assert a.get(P+"/principal").json()["merchant_ids"]==[pa["memberships"][0]["id"]]
        grants[pb["user_id"]]={"operator":True}
        assert b.get(P+"/ops").status_code==200
        assert b.get(P+"/profile").status_code==403
        grants.clear()
        ports.pop("rfq.list")
        assert a.get(P+"/rfqs").status_code==503
        cookie=a.cookies.get("rio_sid")
        assert a.post("/v1/auth/logout").status_code==403
        assert a.post("/v1/auth/logout",headers=headers(sa)).status_code==200
        assert a.get(P+"/profile").status_code==401
        a.cookies.set("rio_sid",cookie)
        assert a.get(P+"/profile").status_code==401
        with sessions.begin() as s:
            s.execute(update(SessionRow).where(SessionRow.user_id==pb["user_id"]).values(expires_at=now()-1))
        assert b.get(P+"/profile").status_code==401
    sessions.kw["bind"].dispose()
    app2,sessions2,mail2,_,_=make_app(db)
    with TestClient(app2) as a:
        login=a.post("/v1/auth/login",json={"email":"a@example.com","password":PASSWORD})
        assert login.status_code==200
        assert a.get(P+"/addresses").json()["items"][0]["revision"]==2
        assert a.get(P+"/support").json()["items"][0]["state"]=="OPEN_TEST"
        assert a.post("/v1/auth/reset-request",json={"email":"a@example.com"}).status_code==200
        reset=token(mail2,"a@example.com","reset")
        assert a.post("/v1/auth/reset-confirm",json={"token":reset,"password":NEW_PASSWORD}).status_code==200
        assert a.get(P+"/profile").status_code==401
        assert a.post("/v1/auth/reset-confirm",json={"token":reset,"password":NEW_PASSWORD}).status_code==400
        assert a.post("/v1/auth/login",json={"email":"a@example.com","password":PASSWORD}).status_code==401
        assert a.post("/v1/auth/login",json={"email":"a@example.com","password":NEW_PASSWORD}).status_code==200
    sessions2.kw["bind"].dispose()

def test_fixture_dependency_not_in_module():
    import inspect
    import rio_pey_codi.ama_h05 as h05
    source=inspect.getsource(h05)
    assert "from harness" not in source
    assert "test-buyer-" not in source
    assert "Mailer(" not in source

def test_fixture_principal_rejected(tmp_path):
    import pytest
    from rio_pey_codi.ama_h05 import build_router
    app,sessions,_,_,ports=make_app(tmp_path/"reject.sqlite")
    with pytest.raises(ValueError,match="AccountService"):
        build_router(ports=ports,principal_dependency=lambda: {"user_id":"test-buyer-a"})
    sessions.kw["bind"].dispose()
