"""R006: concurrent edits of synthetic address records in the disposable CI database."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from sqlalchemy import select, func
from rio_pey_codi.ama_h05 import Address, Receipt
from harness import make_app, TestClient
from test_account import P, signup, headers, PASSWORD

def test_pg_concurrent_address_revision_and_idempotency(tmp_path):
    url=os.environ.get("H05_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Explicit isolated H05 PostgreSQL service not configured")
    app,sessions,mail,_,_=make_app(tmp_path/"unused.sqlite",database_url=url)
    try:
        assert sessions.kw["bind"].dialect.name=="postgresql"
        with TestClient(app) as a, TestClient(app) as b:
            sa=signup(a,mail,"concurrency@example.com")
            login=b.post("/v1/auth/login",json={"email":"concurrency@example.com","password":PASSWORD})
            assert login.status_code==200
            sb=login.json()
            owner=a.get(P+"/profile").json()["user_id"]
            assert b.get(P+"/profile").json()["user_id"]==owner

            def parallel(method, path, payloads, keys):
                barrier=Barrier(2)
                def send(client, session, payload, key):
                    barrier.wait(timeout=10)
                    return client.request(method,path,json=payload,headers=headers(session,key))
                with ThreadPoolExecutor(max_workers=2) as executor:
                    first=executor.submit(send,a,sa,payloads[0],keys[0])
                    second=executor.submit(send,b,sb,payloads[1],keys[1])
                    return first.result(timeout=30),second.result(timeout=30)

            body={"label":"Concurrent fixture","destination":"TEST-CONCURRENT"}
            x,y=parallel("POST",P+"/addresses",[body,body],["r006-create","r006-create"])
            assert (x.status_code,y.status_code)==(200,200),(x.text,y.text)
            assert x.json()==y.json()
            identifier=x.json()["address_id"]

            # Same expected revision, different intended edits: exactly one wins.
            edits=[{"label":"Candidate A","destination":"TEST-A","expected_revision":1},
                   {"label":"Candidate B","destination":"TEST-B","expected_revision":1}]
            x,y=parallel("PUT",P+"/addresses/"+identifier,edits,["r006-edit-a","r006-edit-b"])
            assert sorted([x.status_code,y.status_code])==[200,409],(x.text,y.text)
            winner=0 if x.status_code==200 else 1
            winner_client,winner_session=((a,sa),(b,sb))[winner]
            winner_key=("r006-edit-a","r006-edit-b")[winner]
            replay=winner_client.put(P+"/addresses/"+identifier,json=edits[winner],
                                     headers=headers(winner_session,winner_key))
            assert replay.status_code==200
            assert replay.json()["revision"]==2

            with sessions() as db:
                rows=db.scalars(select(Address).where(Address.owner_id==owner)).all()
                assert len(rows)==1
                assert rows[0].revision==2
                assert rows[0].label==edits[winner]["label"]
                assert db.scalar(select(func.count()).select_from(Receipt).where(Receipt.actor==owner))==2
    finally:
        sessions.kw["bind"].dispose()
