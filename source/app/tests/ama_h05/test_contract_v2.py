"""Contract v2 acceptance against isolated fixtures, never external databases."""
import os
import pytest
from sqlalchemy import select, func
from rio_pey_codi.ama_h05 import Address, Receipt, make_principal_dependency
from harness import make_app, TestClient
from test_account import P, signup, headers, PASSWORD

def test_v2_cart_projection_pagination_and_read_uow(tmp_path):
    app,sessions,mail,_,ports=make_app(tmp_path/"v2-cart.sqlite")
    seen=[]
    try:
        original=ports["carts.list"]
        def cart_adapter(p,payload,uow):
            assert uow is not None
            seen.append((payload.copy(), uow))
            result=original(p,payload,uow)
            # Synthetic fields that are not in the contract must not escape.
            for row in result["items"]:
                row["internal_test_note"]="NOT_PUBLIC"
            result["internal_test_note"]="NOT_PUBLIC"
            return result
        ports["carts.list"]=cart_adapter
        with TestClient(app) as a, TestClient(app) as b:
            assert a.get(P+"/carts").status_code==401
            signup(a,mail,"a@example.com")
            signup(b,mail,"b@example.com")
            response=a.get(P+"/carts?limit=1")
            assert response.status_code==200
            data=response.json()
            assert set(data)=={"items","next_cursor"}
            assert set(data["items"][0])=={"cart_id","name","state","revision","line_count","updated_at"}
            assert data["items"][0]["cart_id"]=="test-cart-a"
            assert "NOT_PUBLIC" not in response.text
            assert b.get(P+"/carts").json()=={"items":[],"next_cursor":None}
            for q in ("limit=0","limit=101","cursor=","cursor=unknown"):
                assert a.get(P+"/carts?"+q).status_code==422
            assert seen[0][0]=={"scope":"own","cursor":None,"limit":1}
            assert not seen[0][1].in_transaction()
            assert seen[0][1] is not seen[1][1]
            ports.pop("carts.list")
            assert a.get(P+"/carts").status_code==503
    finally:
        sessions.kw["bind"].dispose()


def test_v2_secure_configuration_and_local_exception(tmp_path):
    app,sessions,mail,_,ports=make_app(tmp_path/"v2-secure.sqlite")
    try:
        with pytest.raises(ValueError,match="Secure"):
            make_principal_dependency(ports["account.service"])
        with TestClient(app) as a:
            signup(a,mail,"a@example.com")
            assert a.get(P+"/profile").status_code==200
            # Same isolated app, different non-loopback destination.
            assert a.get("http://testserver"+P+"/principal").status_code==403
        with TestClient(app,client=("192.0.2.10",50000)) as external:
            assert external.get(P+"/principal").status_code==403
    finally:
        sessions.kw["bind"].dispose()
    app,sessions,mail,_,ports=make_app(tmp_path/"v2-https.sqlite",cookie_secure=True)
    try:
        assert callable(make_principal_dependency(ports["account.service"]))
        with TestClient(app,base_url="https://testserver") as a:
            signup(a,mail,"a@example.com")
            assert a.get(P+"/profile").status_code==200
    finally:
        sessions.kw["bind"].dispose()


def test_v2_postgresql_persistence_and_owner_isolation(tmp_path):
    url=os.environ.get("H05_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Explicit isolated H05 PostgreSQL service not configured")
    app,sessions,mail,_,_=make_app(tmp_path/"unused.sqlite",database_url=url)
    try:
        assert sessions.kw["bind"].dialect.name=="postgresql"
        with TestClient(app) as a, TestClient(app) as b:
            sa=signup(a,mail,"a@example.com")
            sb=signup(b,mail,"b@example.com")
            assert a.get(P+"/carts").json()["items"][0]["cart_id"]=="test-cart-a"
            assert b.get(P+"/carts").json()["items"]==[]
            body={"label":"PG fixture","destination":"TEST-PG"}
            h=headers(sa,"pg-address-create")
            response=a.post(P+"/addresses",json=body,headers=h)
            assert response.status_code==200,response.text
            row=response.json()
            assert a.post(P+"/addresses",json=body,headers=h).json()==row
            assert b.get(P+"/addresses").json()["items"]==[]
            assert b.put(P+"/addresses/"+row["address_id"],json={**body,"expected_revision":1},headers=headers(sb)).status_code==404
            with sessions() as db:
                assert db.scalar(select(func.count()).select_from(Address))==1
                assert db.scalar(select(func.count()).select_from(Receipt))==1
    finally:
        sessions.kw["bind"].dispose()
    app,sessions,_,_,_=make_app(tmp_path/"unused.sqlite",database_url=url)
    try:
        with TestClient(app) as a:
            assert a.post("/v1/auth/login",json={"email":"a@example.com","password":PASSWORD}).status_code==200
            assert a.get(P+"/addresses").json()["items"][0]["address_id"]==row["address_id"]
            assert a.get(P+"/carts").json()["items"][0]["cart_id"]=="test-cart-a"
    finally:
        sessions.kw["bind"].dispose()
