"""Disposable PG service, bounded interleavings; no production claim."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from h00_smoke_app import make_smoke_app
from test_composed_checkout import sign, head, new_cart, ok, P, A
from rio_pey_codi import ama_h01 as h01

@pytest.mark.skipif(os.environ.get("H00_PG_TEST") != "1", reason="explicit disposable PG service only")
def test_inverted_offer_order_concurrent_checkouts():
    app, mail, close = make_smoke_app(enable_checkout=True, pg_test=True)
    try:
        with TestClient(app, base_url="https://testserver") as a, TestClient(app, base_url="https://testserver") as b:
            sa, sb = sign(a,mail,"h00-pg-a"),sign(b,mail,"h00-pg-b")
            def prepare(c, s, names):
                cart = new_cart(c,s)
                catalog = {x["offer_id"]:x for x in ok(c.get(P+"/catalog"))["items"]}
                for name in names:
                    cart = ok(c.post(P+"/carts/"+cart["id"]+"/edit",json={"op":"add","offer_id":name,"qty":2,"offer_revision":catalog[name]["revision"],"expected_revision":cart["revision"]},headers=head(s)))
                q = ok(c.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(s)))
                assert q["total_minor"]==43100
                assert [x["offer_id"] for x in cart["lines"]]==names
                return {"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":43100}
            qa = prepare(a,sa,["test-offer-a","test-offer-b"])
            qb = prepare(b,sb,["test-offer-b","test-offer-a"])
            ready=Barrier(2)
            def confirm(c,s,q):
                ready.wait(timeout=5)
                return c.post(P+"/checkout/confirm",json=q,headers=head(s))
            with ThreadPoolExecutor(max_workers=2) as pool:
                fa=pool.submit(confirm,a,sa,qa)
                fb=pool.submit(confirm,b,sb,qb)
                ra,rb=fa.result(timeout=25),fb.result(timeout=25)
            assert sorted([ra.status_code,rb.status_code])==[200,409],(ra.text,rb.text)
            win,lose=(a,b) if ra.status_code==200 else (b,a)
            assert len(ok(win.get(A+"/orders"))["items"])==1
            assert ok(lose.get(A+"/orders"))["items"]==[]
            with app.state.h00_test_sessions() as db:
                rows={x["offer_id"]:x for x in db.execute(select(h01.offers)).mappings()}
                assert (rows["test-offer-a"]["stock"],rows["test-offer-b"]["stock"])==(3,1)
                assert all(x["held"]==0 for x in rows.values())
                assert len(db.execute(select(h01.reservations).where(h01.reservations.c.state=="CONSUMED")).all())==1
    finally:
        close()


from threading import Event
from time import monotonic, sleep
from test_composed_checkout import add, stock
from test_v2_paths import seller_fixture, W
from rio_pey_codi import ama_h02 as h02, ama_h03 as h03

pytestmark=pytest.mark.skipif(os.environ.get("H00_PG_TEST")!="1",reason="explicit disposable PG service only")

class OrderedGate:
    """Observe distinct backend PIDs and a real PG wait, not just overlapping threads."""
    def __init__(self):
        self.first=Event()
        self.second=Event()
        self.release=Event()
        self.pids={}
    def __call__(self,stage,label,connection):
        if stage=="before":
            self.pids[label]=connection.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            if label=="second": self.second.set()
        elif stage=="after" and label=="first":
            self.first.set()
            if not self.release.wait(4): raise RuntimeError("fixture release timeout")
    def race(self,app,first,second):
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa=pool.submit(first)
            try:
                assert self.first.wait(5),"first never acquired global lock"
                fb=pool.submit(second)
                assert self.second.wait(3),"second never reached global lock"
                assert self.pids["first"]!=self.pids["second"]
                deadline=monotonic()+2
                observed=False
                with app.state.h00_test_sessions.kw["bind"].connect() as conn:
                    while monotonic()<deadline:
                        blockers=conn.exec_driver_sql("SELECT pg_blocking_pids(%s)",(self.pids["second"],)).scalar_one()
                        if self.pids["first"] in blockers:
                            observed=True
                            break
                        sleep(.02)
                assert observed,"PG lock wait not observed"
            finally:
                self.release.set()
            return fa.result(timeout=15),fb.result(timeout=15)

def marked(s,label,key):
    return {**head(s,key),"X-H00-Test-Gate":label}

def confirmed_order(a,sa):
    cart=ok(add(a,sa,new_cart(a,sa)))
    q=ok(a.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(sa)))
    return ok(a.post(P+"/checkout/confirm",json={"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":25100},headers=head(sa)))

@pytest.mark.parametrize("cancel_first",[True,False])
def test_actual_h01_h02_cancel_vs_processing(cancel_first):
    gate=OrderedGate()
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True,pg_gate_probe=gate)
    schema=app.state.h00_test_schema
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-race-buyer"),sign(b,mail,"h00-race-seller")
            merchant=seller_fixture(app,b,sb)
            order=confirmed_order(a,sa)
            assert stock(a)["stock_available"]==3
            path=P+"/orders/"+order["order_id"]+"/transition"
            common={"expected_revision":order["revision"],"group_id":order["groups"][0]["group_id"]}
            cancel={**common,"next_state":"CANCELLED"}
            process={**common,"next_state":"PROCESSING_SIMULATED"}
            call_cancel=lambda label:a.post(path,json=cancel,headers=marked(sa,label,"cancel-race"))
            call_process=lambda label:b.post(path,json=process,headers=marked(sb,label,"process-race"))
            first,second=gate.race(app,lambda:(call_cancel if cancel_first else call_process)("first"),lambda:(call_process if cancel_first else call_cancel)("second"))
            assert (first.status_code,second.status_code)==(200,409),(first.text,second.text)
            final=ok(a.get(A+"/orders/"+order["order_id"]))
            assert final["groups"][0]["state"]==("CANCELLED" if cancel_first else "PROCESSING_SIMULATED")
            assert stock(a)["stock_available"]==(5 if cancel_first else 3)
            with app.state.h00_test_sessions() as db:
                reversals=db.execute(select(h01.reversals)).mappings().all()
                assert len(reversals)==int(cancel_first)
                if reversals: assert reversals[0]["group_id"]==common["group_id"]
            if cancel_first:
                assert ok(a.post(path,json=cancel,headers=head(sa,"cancel-race")))==first.json()
                assert stock(a)["stock_available"]==5
            expected=first.json()
    finally:
        close()
    # Recreate application/engine against the same committed database, no seed writes.
    resumed,_,stop=make_smoke_app(enable_checkout=True,pg_test=True,resume_schema=schema)
    try:
        with TestClient(resumed,base_url="https://testserver") as a:
            fresh=ok(a.post("/v1/auth/login",json={"email":"h00-race-buyer@example.com","password":"fixture-only-passphrase"}))
            assert ok(a.get(A+"/orders/"+order["order_id"]))==final
            if cancel_first:
                assert ok(a.post(path,json=cancel,headers=head(fresh,"cancel-race")))==expected
            else:
                assert a.post(path,json={**cancel,"expected_revision":final["revision"]},headers=head(fresh,"post-restart-deny")).status_code==409
            assert stock(a)["stock_available"]==(5 if cancel_first else 3)
            with resumed.state.h00_test_sessions() as db:
                assert len(db.execute(select(h01.reversals)).all())==int(cancel_first)
                assert len(db.execute(select(h02.receipts).where(h02.receipts.c.key=="cancel-race")).all())==int(cancel_first)
    finally:
        stop()

@pytest.mark.parametrize("contribution_first",[True,False])
def test_actual_h02_h03_checkout_vs_contribution(contribution_first):
    gate=OrderedGate()
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True,pg_gate_probe=gate)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-ob-owner"),sign(b,mail,"h00-ob-contributor")
            cart=ok(add(a,sa,new_cart(a,sa)))
            wish=ok(a.post(W+"/draft",json={"expected_revision":0,"cart_id":cart["id"],"title":"Deseo de ejemplo","story":"Lectura ficticia","beneficiary":"self","consent":True},headers=head(sa)))
            path=W+"/"+wish["wish_id"]
            preview=ok(a.get(path+"/preview"))
            pub=ok(a.post(path+"/publish",json={"expected_revision":wish["revision"],"preview_token":preview["preview_token"],"confirm":True},headers=head(sa)))
            q=ok(a.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],"delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(sa)))
            confirm={"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":25100}
            contribution={"expected_revision":pub["revision"],"amount_minor":100}
            c=lambda label:a.post(P+"/checkout/confirm",json=confirm,headers=marked(sa,label,"checkout-race"))
            w=lambda label:b.post(path+"/review",json=contribution,headers=marked(sb,label,"contribution-race"))
            first,second=gate.race(app,lambda:(w if contribution_first else c)("first"),lambda:(c if contribution_first else w)("second"))
            assert (first.status_code,second.status_code)==(200,409),(first.text,second.text)
            assert stock(a)["stock_available"]==(5 if contribution_first else 3)
            assert len(ok(a.get(A+"/orders"))["items"])==int(not contribution_first)
            with app.state.h00_test_sessions() as db:
                contributions=db.execute(select(h03.contributions)).mappings().all()
                assert len(contributions)==int(contribution_first)
                assert len(db.execute(select(h03.ledger)).all())==int(contribution_first)
                if contributions: assert contributions[0]["state"]=="PENDING"
    finally:
        close()

def test_reversal_rolls_back_when_order_write_fails():
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True)
    try:
        with TestClient(app,base_url="https://testserver") as a:
            sa=sign(a,mail,"h00-rollback-buyer")
            order=confirmed_order(a,sa)
            engine=app.state.h00_test_sessions.kw["bind"]
            # Fixture-only CHECK rejects the H02 order state after the real H01 reversal.
            with engine.begin() as conn:
                conn.exec_driver_sql("ALTER TABLE ama_h02_resource ADD CONSTRAINT h00_reject_cancel CHECK (kind <> 'order' OR data->>'state' <> 'CANCELLED')")
            path=P+"/orders/"+order["order_id"]+"/transition"
            payload={"expected_revision":order["revision"],"group_id":order["groups"][0]["group_id"],"next_state":"CANCELLED"}
            key=head(sa,"rollback-retry")
            rejected=a.post(path,json=payload,headers=key)
            assert rejected.status_code==409,rejected.text
            assert stock(a)["stock_available"]==3
            assert ok(a.get(A+"/orders/"+order["order_id"]))==order
            with app.state.h00_test_sessions() as db:
                assert db.execute(select(h01.reversals)).all()==[]
                assert not db.execute(select(h02.receipts).where(h02.receipts.c.key=="rollback-retry")).first()
            with engine.begin() as conn:
                conn.exec_driver_sql("ALTER TABLE ama_h02_resource DROP CONSTRAINT h00_reject_cancel")
            cancelled=ok(a.post(path,json=payload,headers=key))
            assert cancelled["state"]=="CANCELLED" and stock(a)["stock_available"]==5
            assert ok(a.post(path,json=payload,headers=key))==cancelled
    finally:
        close()


def test_reversal_replay_after_application_and_engine_recreation():
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True)
    try:
        schema=app.state.h00_test_schema
        with TestClient(app,base_url="https://testserver") as a:
            sa=sign(a,mail,"h00-restart-buyer")
            order=confirmed_order(a,sa)
            path=P+"/orders/"+order["order_id"]+"/transition"
            body={"expected_revision":order["revision"],"group_id":order["groups"][0]["group_id"],"next_state":"CANCELLED"}
            result=ok(a.post(path,json=body,headers=head(sa,"restart-reversal")))
            assert stock(a)["stock_available"]==5
    finally:
        close()
    # Fresh app, engine, mailer and session factory; no reseed, no cached receipt.
    second,new_mail,stop=make_smoke_app(enable_checkout=True,pg_test=True,resume_schema=schema)
    try:
        with TestClient(second,base_url="https://testserver") as a:
            ss=ok(a.post("/v1/auth/login",json={"email":"h00-restart-buyer@example.com","password":"fixture-only-passphrase"}))
            assert ok(a.post(path,json=body,headers=head(ss,"restart-reversal")))==result
            assert ok(a.get(A+"/orders/"+order["order_id"]))==result
            assert stock(a)["stock_available"]==5
            with second.state.h00_test_sessions() as db:
                assert len(db.execute(select(h01.reversals)).all())==1
                assert len(db.execute(select(h02.receipts).where(h02.receipts.c.key=="restart-reversal")).all())==1
    finally:
        stop()


def test_consolidated_sql_chain_and_guarded_reapply():
    from pathlib import Path
    from sqlalchemy.exc import DBAPIError
    from psycopg import Error as PsycopgError
    from h00_migrations import STEPS, DOWN, guard, sql_file, assert_schema, apply_chain
    root=Path(__file__).resolve().parents[4]
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True,pg_sql_migrations=True)
    try:
        engine=app.state.h00_test_sessions.kw["bind"]
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sa,sb=sign(a,mail,"h00-migrate-owner"),sign(b,mail,"h00-migrate-contributor")
            order=confirmed_order(a,sa)
            cart=ok(add(a,sa,new_cart(a,sa)))
            wish=ok(a.post(W+"/draft",json={"expected_revision":0,"cart_id":cart["id"],"title":"Deseo de ejemplo","story":"Lectura ficticia","beneficiary":"self","consent":True},headers=head(sa)))
            path=W+"/"+wish["wish_id"]
            preview=ok(a.get(path+"/preview"))
            pub=ok(a.post(path+"/publish",json={"expected_revision":wish["revision"],"preview_token":preview["preview_token"],"confirm":True},headers=head(sa)))
            pending=ok(b.post(path+"/review",json={"expected_revision":pub["revision"],"amount_minor":100},headers=head(sb)))
            assert pending["state"]=="PENDING"
            with engine.begin() as conn:
                guard(conn)
                assert assert_schema(conn)==24
                assert [x[0] for x in conn.exec_driver_sql("SELECT step FROM ama_h00_migration_receipt ORDER BY ordinal")]==[x[0] for x in STEPS]
                baseline=conn.exec_driver_sql("SELECT * FROM ama_h03_ledger ORDER BY id").fetchall()
                assert len(baseline)==1
                sql_file(conn,root,DOWN)
                assert conn.exec_driver_sql("SELECT to_regclass('ama_h03_remediation')").scalar_one() is None
                sql_file(conn,root,"h03/migrations/002_remediation_postgres.sql")
                assert assert_schema(conn)==24
                assert conn.exec_driver_sql("SELECT * FROM ama_h03_ledger ORDER BY id").fetchall()==baseline
                conn.exec_driver_sql("INSERT INTO ama_h03_remediation(id,wish_id,publication_ref,reason,state) VALUES ('fixture-row',%s,'fixture-ref','publication_missing','OPEN')",(wish["wish_id"],))
            with pytest.raises((DBAPIError,PsycopgError),match="remediation_evidence_retained"):
                with engine.begin() as conn: sql_file(conn,root,DOWN)
            with pytest.raises(DBAPIError,match="append_only"):
                with engine.begin() as conn: conn.exec_driver_sql("UPDATE ama_h03_ledger SET amount_minor=2")
            with pytest.raises(RuntimeError,match="must be unmigrated"):
                apply_chain(engine,root)
            with engine.connect() as conn:
                assert conn.exec_driver_sql("SELECT count(*) FROM ama_h03_remediation").scalar_one()==1
                assert conn.exec_driver_sql("SELECT * FROM ama_h03_ledger ORDER BY id").fetchall()==baseline
                assert conn.exec_driver_sql("SELECT count(*) FROM ama_h00_migration_receipt").scalar_one()==6
            assert ok(a.get(A+"/orders/"+order["order_id"]))==order
            assert stock(a)["stock_available"]==3
            assert ok(a.get(A+"/wishes"))["items"][0]["wish_id"]==wish["wish_id"]
    finally:
        close()


def test_real_http_process_restart_retains_race_and_reversal(tmp_path):
    """Distinct OS server processes, real HTTPS, same committed disposable PG schema."""
    import json
    import signal
    import ssl
    import subprocess
    import sys
    from pathlib import Path
    from contextlib import contextmanager
    import httpx

    # Provision synthetic identities and the isolated schema once; children resume without seeds.
    app,mail,close=make_smoke_app(enable_checkout=True,pg_test=True)
    try:
        schema=app.state.h00_test_schema
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            sign(a,mail,"h00-process-a")
            sign(b,mail,"h00-process-b")
    finally:
        close()
    cert,key=tmp_path/"cert.pem",tmp_path/"key.pem"
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
        "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
        "-keyout",str(key),"-out",str(cert)],check=True,timeout=15,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    tls=ssl.create_default_context(cafile=str(cert))
    helper=Path(__file__).with_name("h00_process_server.py")
    @contextmanager
    def running(label):
        ready=tmp_path/(label+".json")
        log=tmp_path/(label+".log")
        with log.open("w") as out:
            child=subprocess.Popen([sys.executable,str(helper),schema,str(ready),str(cert),str(key)],
                stdout=out,stderr=subprocess.STDOUT)
            try:
                deadline=monotonic()+20
                info=None
                while monotonic()<deadline:
                    assert child.poll() is None,"fixture server exited before ready"
                    if ready.exists():
                        info=json.loads(ready.read_text())
                        assert info["pid"]==child.pid and info["schema"]==schema
                        base="https://127.0.0.1:"+str(info["port"])
                        try:
                            with httpx.Client(verify=tls,trust_env=False,timeout=1) as probe:
                                if probe.get(base+"/").status_code==200: break
                        except httpx.TransportError:
                            pass
                    sleep(.05)
                else:
                    raise AssertionError("HTTPS fixture server readiness timeout")
                assert info is not None
                yield child.pid,base
            finally:
                if child.poll() is None:
                    child.send_signal(signal.SIGTERM)
                    try:
                        child.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                        raise AssertionError("SIGTERM shutdown timeout")
                assert child.returncode in (0,-signal.SIGTERM),child.returncode
        assert "Finished server process" in log.read_text(),"graceful shutdown not observed"

    def client(base):
        return httpx.Client(base_url=base,verify=tls,trust_env=False,timeout=12)
    def login(c,label):
        return ok(c.post("/v1/auth/login",json={"email":"h00-process-"+label+"@example.com",
                                                "password":"fixture-only-passphrase"}))
    def prepare(c,s):
        cart=new_cart(c,s)
        offer=stock(c)
        cart=ok(c.post(P+"/carts/"+cart["id"]+"/edit",json={"op":"add","offer_id":"test-offer-a",
            "qty":4,"offer_revision":offer["revision"],"expected_revision":cart["revision"]},headers=head(s)))
        q=ok(c.post(P+"/checkout/quote",json={"cart_id":cart["id"],"expected_revision":cart["revision"],
            "delivery_mode":"PICKUP","synthetic_destination_id":"test-destination-a"},headers=head(s)))
        assert q["total_minor"]==50200
        return {"quote_id":q["id"],"expected_revision":q["revision"],"accept":True,"total_minor":50200}

    with running("first") as (pid1,base):
        with client(base) as a,client(base) as b:
            sa,sb=login(a,"a"),login(b,"b")
            qa,qb=prepare(a,sa),prepare(b,sb)
            ready=Barrier(2)
            def confirm(c,s,q,k):
                ready.wait(timeout=5)
                return c.post(P+"/checkout/confirm",json=q,headers=head(s,k))
            with ThreadPoolExecutor(max_workers=2) as pool:
                fa=pool.submit(confirm,a,sa,qa,"process-confirm-a")
                fb=pool.submit(confirm,b,sb,qb,"process-confirm-b")
                ra,rb=fa.result(timeout=20),fb.result(timeout=20)
            assert sorted([ra.status_code,rb.status_code])==[200,409]
            if ra.status_code==200:
                winner,session,body,confirm_key,label,other=a,sa,qa,"process-confirm-a","a","b"
                order=ra.json()
            else:
                winner,session,body,confirm_key,label,other=b,sb,qb,"process-confirm-b","b","a"
                order=rb.json()
            assert stock(winner)["stock_available"]==1
            assert order["state"]=="CONFIRMED_SIMULATED" and order["payment"]=="NOT_ATTEMPTED"
            oid=order["order_id"]
            # Confirmed order is eligible for the simulation-state check, but the
            # simulation adapter gate remains closed in this fixture.
            denied=winner.post(P+"/checkout/pay",json={"order_id":oid,"expected_revision":order["revision"],
                "accept_simulation":True},headers=head(session))
            assert (denied.status_code,denied.json().get("detail"))==(503,"simulation gate closed")
            path=P+"/orders/"+oid+"/transition"
            cancellation={"expected_revision":order["revision"],"group_id":order["groups"][0]["group_id"],
                          "next_state":"CANCELLED"}
            cancelled=ok(winner.post(path,json=cancellation,headers=head(session,"process-cancel")))
            assert cancelled["state"]=="CANCELLED" and stock(winner)["stock_available"]==5

    # Fresh operating-system PID, no reseed, no shared in-process app or engine.
    with running("second") as (pid2,base):
        assert pid2!=pid1
        with client(base) as a,client(base) as b:
            sa=login(a,label)
            sb=login(b,other)
            assert ok(a.get(A+"/orders/"+oid))==cancelled
            assert ok(a.post(path,json=cancellation,headers=head(sa,"process-cancel")))==cancelled
            assert a.post(P+"/checkout/confirm",json={**body,"total_minor":50201},headers=head(sa,confirm_key)).status_code==409
            assert b.get(A+"/orders/"+oid).status_code==404
            assert ok(b.get(A+"/orders"))["items"]==[]
            # Cancellation is a state denial, checked before the simulation gate.
            denied=a.post(P+"/checkout/pay",json={"order_id":oid,"expected_revision":cancelled["revision"],
                "accept_simulation":True},headers=head(sa))
            assert (denied.status_code,denied.json().get("detail"))==(409,"simulation not accepted")
            assert stock(a)["stock_available"]==5
    resumed,_,stop=make_smoke_app(enable_checkout=True,pg_test=True,resume_schema=schema)
    try:
        with resumed.state.h00_test_sessions() as db:
            assert len(db.execute(select(h01.reversals)).all())==1
            assert len(db.execute(select(h02.receipts).where(h02.receipts.c.key=="process-cancel")).all())==1
            assert len(db.execute(select(h01.reservations).where(h01.reservations.c.state=="CONSUMED")).all())==1
            assert db.execute(select(h01.offers.c.stock).where(h01.offers.c.offer_id=="test-offer-a")).scalar_one()==5
    finally:
        stop()
