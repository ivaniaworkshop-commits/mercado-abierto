from fastapi.testclient import TestClient
from h00_smoke_app import make_smoke_app

def test_composed_read_boundary():
    app, mail, close = make_smoke_app()
    try:
        with TestClient(app, base_url="https://testserver") as guest:
            assert guest.get("/").status_code == 200
            for h in ("h01","h02","h03","h04","h05"):
                assert guest.get("/ama/"+h+"/").status_code == 200
            a=guest.get("/api/ama/v1/seller/catalog")
            b=guest.get("/api/ama/v1/buyer/catalog")
            assert a.status_code == b.status_code == 200, (a.text,b.text)
            assert a.json()["items"] == b.json()["items"]
            assert len(a.json()["items"]) == 2
            assert guest.get("/api/ama/v1/account/profile").status_code == 401
            assert guest.get("/api/ama/v1/account/orders").status_code == 401
            assert guest.get("/api/ama/v1/account/profile",headers={"X-User-Id":"test-buyer-a","X-Roles":"OPERATOR"}).status_code == 401
            assert guest.get("/api/ama/v1/account/profile").headers["cache-control"] == "no-store"
    finally:
        close()

def test_real_account_to_module_read_ports_and_deny_unwired():
    app, mail, close = make_smoke_app()
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            identities=[]
            for i,c in enumerate((a,b)):
                email=f"h00-{i}@example.com"
                signup=c.post("/v1/auth/signup",json={"email":email,"password":"fixture-only-passphrase","business_name":"Negocio ficticio"})
                assert signup.status_code==201, signup.text
                token=next(m["token"] for m in reversed(mail.outbox) if m["email"]==email and m["kind"]=="verify")
                verify=c.post("/v1/auth/verify-email",json={"token":token})
                assert verify.status_code==200, verify.text
                identities.append(c.get("/api/ama/v1/account/principal").json()["user_id"])
                for route in ("orders","wishes","rfqs"):
                    response=c.get("/api/ama/v1/account/"+route)
                    assert response.status_code==200, (route,response.text)
                    assert response.json()["items"]==[]
                assert c.get("/api/ama/v1/account/carts").json()["items"]==[]
                assert c.get("/api/ama/v1/account/ops").status_code==403
            assert identities[0]!=identities[1]
            assert a.get("/api/ama/v1/buyer/session").json()["user_id"]==identities[0]
            assert b.get("/api/ama/v1/buyer/session").json()["user_id"]==identities[1]
    finally:
        close()
