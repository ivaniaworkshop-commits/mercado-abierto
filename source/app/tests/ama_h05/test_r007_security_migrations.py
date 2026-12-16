"""R007: security endpoint/UI and direct migration SQL in isolated fixtures."""
import os
import uuid
from pathlib import Path
import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from playwright.sync_api import sync_playwright, expect
from rio_pey_codi.ama_h05 import Address, Ticket, Receipt, H05Base
from rio_pey_codi.identity import SESSION_IDLE_S, SESSION_ABSOLUTE_S, now
from rio_pey_codi.models import SessionRow
from harness import make_app, TestClient
from test_account import P, signup, headers
from test_browser import serve, onboard

def test_account_security_direct(tmp_path):
    app,sessions,mail,grants,_=make_app(tmp_path/"security.sqlite",cookie_secure=True)
    try:
        with TestClient(app,base_url="https://testserver") as a, TestClient(app,base_url="https://testserver") as b:
            path=P+"/security"
            assert a.get(path,headers={"X-User-Id":"fake","X-Roles":"OPERATOR"}).status_code==401
            sa=signup(a,mail,"a@example.com")
            signup(b,mail,"b@example.com")
            expected={"email_verified":True,"csrf_required":True,
                      "session_idle_seconds":SESSION_IDLE_S,"session_absolute_seconds":SESSION_ABSOLUTE_S,
                      "real_payments":False,"privacy":"OWNER_ONLY"}
            for client in (a,b):
                response=client.get(path)
                assert response.status_code==200
                assert response.json()==expected
                assert response.headers["cache-control"]=="no-store"
            assert a.get("http://testserver"+path).status_code==401
            owner=b.get(P+"/profile").json()["user_id"]
            grants[owner]={"operator":True}
            assert b.get(path).json()==expected
            assert b.get(P+"/profile").status_code==403
            assert a.post("/v1/auth/logout",headers=headers(sa)).status_code==200
            assert a.get(path).status_code==401
            assert b.get(path).status_code==200
            with sessions.begin() as db:
                for row in db.scalars(select(SessionRow).where(SessionRow.user_id==owner)):
                    row.expires_at=now()-1
            assert b.get(path).status_code==401
    finally:
        sessions.kw["bind"].dispose()

def test_account_security_browser(tmp_path):
    app,sessions,mail,_,_=make_app(tmp_path/"security-browser.sqlite")
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                with serve(app) as url:
                    page=browser.new_page()
                    onboard(page,url,mail,"a@example.com")
                    page.locator('[data-view="security"]').click()
                    expect(page.get_by_test_id("status")).to_have_text("Consulta completada")
                    expect(page.get_by_test_id("result")).to_contain_text('"csrf_required": true')
                    expect(page.get_by_test_id("result")).to_contain_text('"real_payments": false')
                    expect(page.get_by_test_id("result")).to_contain_text('"privacy": "OWNER_ONLY"')
                    page.get_by_test_id("logout").click()
                    expect(page.get_by_test_id("status")).to_have_text("Sesión cerrada")
                    expect(page.locator('[data-view="security"]')).to_be_hidden()
            finally:
                browser.close()
    finally:
        sessions.kw["bind"].dispose()

MIGRATIONS=Path(__file__).resolve().parents[4]/"ama/parallel/r001/h05/migrations"
def apply_sql(conn,name):
    # These frozen-format files contain simple DDL and full-line comments.
    source="\n".join(line for line in (MIGRATIONS/name).read_text().splitlines()
                     if not line.lstrip().startswith("--"))
    for statement in source.split(";"):
        if statement.strip():
            conn.exec_driver_sql(statement)

def assert_schema(conn,schema=None):
    i=inspect(conn)
    for table in H05Base.metadata.sorted_tables:
        actual=i.get_columns(table.name,schema=schema)
        assert [c["name"] for c in actual]==[c.name for c in table.columns]
        assert {c["name"]:c["nullable"] for c in actual}=={c.name:c.nullable for c in table.columns}
        assert i.get_pk_constraint(table.name,schema=schema)["constrained_columns"]==[c.name for c in table.primary_key.columns]
        assert {x["name"]:x["column_names"] for x in i.get_indexes(table.name,schema=schema)}=={
            x.name:[c.name for c in x.columns] for x in table.indexes}
        for column, observed in zip(table.columns,actual):
            assert column.type._type_affinity is observed["type"]._type_affinity
            assert getattr(column.type,"length",None)==getattr(observed["type"],"length",None)

@pytest.mark.parametrize("dialect",["sqlite","postgresql"])
def test_direct_migration_up_down_reapply(dialect):
    if dialect=="postgresql":
        url=os.environ.get("H05_TEST_DATABASE_URL")
        if not url:
            pytest.skip("Explicit isolated H05 PostgreSQL service not configured")
        parsed=make_url(url)
        if (parsed.host not in ("127.0.0.1","localhost","::1")
                or parsed.database!="ama_h05_test" or parsed.get_backend_name()!="postgresql"):
            raise ValueError("Only isolated local H05 PostgreSQL test database allowed")
    else:
        url="sqlite:///:memory:"
    engine=create_engine(url)
    try:
        with engine.connect() as conn:
            tx=conn.begin()
            try:
                schema=None
                if dialect=="postgresql":
                    schema="h05_r007_"+uuid.uuid4().hex
                    conn.exec_driver_sql("CREATE SCHEMA "+schema)
                    conn.exec_driver_sql("SET LOCAL search_path TO "+schema)
                    assert conn.exec_driver_sql("SELECT current_schema()").scalar_one()==schema
                names={t.name for t in H05Base.metadata.sorted_tables}
                assert not names.intersection(inspect(conn).get_table_names(schema=schema))
                apply_sql(conn,"001_up.sql")
                assert_schema(conn,schema)
                with Session(bind=conn,join_transaction_mode="rollback_only") as db:
                    db.add_all([Address(id="a",owner_id="synthetic",label="Fixture",destination="TEST-R007",revision=1),
                                Ticket(id="t",owner_id="synthetic",category="ACCOUNT",message="Fixture",state="OPEN_TEST"),
                                Receipt(actor="synthetic",action="create",key="fixture",digest="0"*64,result="{}")])
                    db.flush()
                    db.commit()
                with Session(bind=conn,join_transaction_mode="rollback_only") as db:
                    assert db.get(Address,"a").revision==1
                    assert db.get(Ticket,"t").state=="OPEN_TEST"
                    assert db.get(Receipt,("synthetic","create","fixture")).result=="{}"
                apply_sql(conn,"001_down.sql")
                assert not names.intersection(inspect(conn).get_table_names(schema=schema))
                apply_sql(conn,"001_up.sql")
                assert_schema(conn,schema)
                for name in names:
                    assert conn.exec_driver_sql("SELECT count(*) FROM "+name).scalar_one()==0
                apply_sql(conn,"001_down.sql")
                assert not names.intersection(inspect(conn).get_table_names(schema=schema))
            finally:
                tx.rollback()
    finally:
        engine.dispose()
