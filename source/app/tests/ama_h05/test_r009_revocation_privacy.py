"""R009 isolated synthetic account regressions; no external services."""
from sqlalchemy import select
from rio_pey_codi.ama_h05 import Address, Ticket, Receipt
from rio_pey_codi.models import SessionRow, OneTimeToken
from rio_pey_codi.identity import sha
from harness import make_app, TestClient
from test_account import P, PASSWORD, NEW_PASSWORD, signup, headers, token


def test_reset_all_sessions_and_unused_tokens_after_restart(tmp_path):
    db_path = tmp_path / "reset-multi.sqlite"
    app, sessions, mail, _, _ = make_app(db_path)
    payload = {"label": "Fixture A", "destination": "TEST-A"}
    try:
        with TestClient(app) as a, TestClient(app) as second, TestClient(app) as b:
            sa = signup(a, mail, "a@example.com")
            sb = signup(b, mail, "b@example.com")
            login = second.post("/v1/auth/login", json={"email": "a@example.com", "password": PASSWORD})
            assert login.status_code == 200
            sc = login.json()
            cookies = [c.cookies.get("rio_sid") for c in (a, second, b)]
            assert all(cookies) and len(set(cookies)) == 3
            assert a.post(P+"/addresses", json=payload, headers=headers(sa, "pre-reset")).status_code == 200
            assert second.get(P+"/addresses").json() == a.get(P+"/addresses").json()
            assert b.get(P+"/addresses").json()["items"] == []
            for _ in range(2):
                assert a.post("/v1/auth/reset-request", json={"email": "a@example.com"}).status_code == 200
                if _ == 0:
                    unused = token(mail, "a@example.com", "reset")
            chosen = token(mail, "a@example.com", "reset")
            assert chosen != unused
            assert a.post("/v1/auth/reset-confirm", json={"token": chosen, "password": NEW_PASSWORD}).status_code == 200
            for c, session in ((a, sa), (second, sc)):
                assert c.get(P+"/security").status_code == 401
                assert c.post(P+"/addresses", json=payload, headers=headers(session, "denied")).status_code == 401
            assert b.get(P+"/security").status_code == 200
            with sessions() as s:
                assert all(s.get(SessionRow, sha(c)) is None for c in cookies[:2])
                assert s.get(SessionRow, sha(cookies[2])) is not None
                assert all(s.get(OneTimeToken, sha(t)).used_at is not None for t in (chosen, unused))
                assert len(s.scalars(select(Address)).all()) == 1
                assert len(s.scalars(select(Receipt)).all()) == 1
    finally:
        sessions.kw["bind"].dispose()

    app2, sessions2, _, _, _ = make_app(db_path)
    try:
        with TestClient(app2) as a, TestClient(app2) as second, TestClient(app2) as b:
            for client, cookie in zip((a, second, b), cookies):
                client.cookies.set("rio_sid", cookie)
            for client in (a, second):
                assert client.get(P+"/profile").status_code == 401
            assert b.get(P+"/profile").json()["user_id"] == sb["user_id"]
            for t in (chosen, unused):
                assert a.post("/v1/auth/reset-confirm", json={"token": t, "password": PASSWORD}).status_code == 400
            assert a.post("/v1/auth/login", json={"email": "a@example.com", "password": PASSWORD}).status_code == 401
            a.cookies.clear()
            fresh = a.post("/v1/auth/login", json={"email": "a@example.com", "password": NEW_PASSWORD})
            assert fresh.status_code == 200
            assert fresh.json()["user_id"] == sa["user_id"]
            assert a.post(P+"/addresses", json=payload, headers=headers(sa, "pre-reset")).status_code == 403
            assert len(a.get(P+"/addresses").json()["items"]) == 1
            assert b.get(P+"/addresses").json()["items"] == []
    finally:
        sessions2.kw["bind"].dispose()


def test_receipt_actor_action_namespace_after_restart(tmp_path):
    db_path = tmp_path / "receipt-privacy.sqlite"
    app, sessions, mail, _, _ = make_app(db_path)
    key = "same-key"
    address_a = {"label": "A-only", "destination": "TEST-A"}
    address_b = {"label": "B-only", "destination": "TEST-B"}
    support_a = {"category": "PRIVACY", "message": "Synthetic A"}
    support_b = {"category": "ACCOUNT", "message": "Synthetic B"}
    def write(client, session, route, body):
        response = client.post(P+route, json=body, headers=headers(session, key))
        assert response.status_code == 200, response.text
        return response.json()
    try:
        with TestClient(app) as a, TestClient(app) as b:
            sa = signup(a, mail, "a@example.com")
            sb = signup(b, mail, "b@example.com")
            ra = write(a, sa, "/addresses", address_a)
            rb = write(b, sb, "/addresses", address_b)
            ta = write(a, sa, "/support", support_a)
            tb = write(b, sb, "/support", support_b)
            assert ra["address_id"] != rb["address_id"]
            assert ta["ticket_id"] != tb["ticket_id"]
            assert a.post(P+"/support", json=support_b, headers=headers(sa,key)).status_code == 409
            assert b.put(P+"/addresses/"+ra["address_id"], json={**address_b,"expected_revision":1}, headers=headers(sb,key)).status_code == 404
            cookies = [c.cookies.get("rio_sid") for c in (a,b)]
    finally:
        sessions.kw["bind"].dispose()
    app2, sessions2, _, grants, _ = make_app(db_path)
    try:
        with TestClient(app2) as a, TestClient(app2) as b:
            for client, cookie in zip((a,b),cookies):
                client.cookies.set("rio_sid",cookie)
            for client, session, address, support, r, t in ((a,sa,address_a,support_a,ra,ta),(b,sb,address_b,support_b,rb,tb)):
                assert write(client,session,"/addresses",address) == r
                assert write(client,session,"/support",support) == t
                addresses = client.get(P+"/addresses").json()["items"]
                tickets = client.get(P+"/support").json()["items"]
                assert addresses == [{**r, **address}]
                assert tickets == [{"ticket_id":t["ticket_id"],"category":support["category"],"state":"OPEN_TEST"}]
            grants[sb["user_id"]] = {"operator":True}
            assert b.get(P+"/ops").status_code == 200
            assert b.get(P+"/addresses").status_code == 403
            assert b.get(P+"/support").status_code == 403
            assert b.post(P+"/support",json=support_b,headers=headers(sb,key)).status_code == 403
            grants.clear()
            assert write(b,sb,"/support",support_b) == tb
            with sessions2() as s:
                assert {x.owner_id for x in s.scalars(select(Address))} == {sa["user_id"],sb["user_id"]}
                assert {x.owner_id for x in s.scalars(select(Ticket))} == {sa["user_id"],sb["user_id"]}
                rows = s.scalars(select(Receipt)).all()
                assert len(rows) == 4
                assert {(x.actor,x.action,x.key) for x in rows} == {
                    (uid,action,key) for uid in (sa["user_id"],sb["user_id"])
                    for action in ("address:create","support:create")}
    finally:
        sessions2.kw["bind"].dispose()
