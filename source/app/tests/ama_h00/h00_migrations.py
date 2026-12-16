"""H00 test-only migration chain; never imported by production app."""
import hashlib
import re
from sqlalchemy import inspect, insert
from rio_pey_codi import ama_h01 as h01, ama_h02 as h02, ama_h03 as h03, ama_h04 as h04, ama_h05 as h05

STEPS=(
 ("H01_METADATA",None),
 ("H02_001","h02/migrations/001.sql"),
 ("H03_001","h03/migrations/001_postgres.sql"),
 ("H04_001","h04/migrations/001.sql"),
 ("H05_001","h05/migrations/001_up.sql"),
 ("H03_002","h03/migrations/002_remediation_postgres.sql"),
)
DOWN="h03/migrations/002_remediation_postgres_down.sql"

def guard(conn):
    db,schema=conn.exec_driver_sql("SELECT current_database(),current_schema()").one()
    if db!="ama_h00_test" or not re.fullmatch(r"ama_h00_[0-9a-f]{32}",schema or ""):
        raise RuntimeError("non-fixture database/schema denied")
    if conn.engine.url.host!="127.0.0.1" or conn.engine.url.port!=5432:
        raise RuntimeError("non-fixture host denied")
    return schema

def sql_file(conn,root,path):
    guard(conn)
    raw=(root/"ama/parallel/r001"/path).read_bytes()
    # Worker scripts may wrap their statements in BEGIN/COMMIT; the outer H00 transaction
    # owns the boundary. Keep PL/pgSQL bodies intact; never split by semicolon.
    lines=raw.decode("utf-8").splitlines()
    body="\n".join(line for line in lines if line.strip().upper() not in ("BEGIN;","COMMIT;"))
    with conn.connection.driver_connection.cursor() as cur:
        cur.execute(body,prepare=False)
    return hashlib.sha256(raw).hexdigest()

def assert_schema(conn):
    schema=guard(conn)
    observed=inspect(conn)
    metas=(h01.metadata,h02.metadata,h03.metadata,h04.metadata,h05.H05Base.metadata)
    expected={t.name:t for md in metas for t in md.tables.values()}
    assert {x for x in observed.get_table_names(schema=schema) if x.startswith("ama_h0") and x!="ama_h00_migration_receipt"}==set(expected)
    for name,table in expected.items():
        columns={c["name"]:c for c in observed.get_columns(name,schema=schema)}
        assert set(columns)==set(table.columns.keys()),name
        for col in table.columns:
            got=columns[col.name]
            assert got["nullable"]==col.nullable,(name,col.name,"nullable")
            assert got["type"]._type_affinity==col.type._type_affinity,(name,col.name,"type")
            assert getattr(got["type"],"length",None)==getattr(col.type,"length",None),(name,col.name,"length")
        assert observed.get_pk_constraint(name,schema=schema)["constrained_columns"]==[c.name for c in table.primary_key.columns],name
        # Required model-defined nonunique indexes and unique constraints must exist.
        ix={tuple(x["column_names"]) for x in observed.get_indexes(name,schema=schema)}
        assert all(tuple(c.name for c in x.columns) in ix for x in table.indexes),name
        unique={tuple(x["column_names"]) for x in observed.get_unique_constraints(name,schema=schema)}
        from sqlalchemy import UniqueConstraint
        assert all(tuple(c.name for c in x.columns) in unique for x in table.constraints if isinstance(x,UniqueConstraint)),name
    return len(expected)

def apply_chain(engine,root):
    with engine.begin() as conn:
        schema=guard(conn)
        conn.exec_driver_sql("SELECT pg_advisory_xact_lock(65100,7001)")
        # No silent repair, partial apply or destructive replacement.
        if any(t.startswith("ama_h0") for t in inspect(conn).get_table_names(schema=schema)):
            raise RuntimeError("AMA fixture must be unmigrated")
        conn.exec_driver_sql("CREATE TABLE ama_h00_migration_receipt (ordinal integer PRIMARY KEY, step text NOT NULL UNIQUE, source_sha256 text)")
        for ordinal,(name,path) in enumerate(STEPS,1):
            if path is None:
                h01.metadata.create_all(conn,checkfirst=False)
                conn.execute(insert(h01.gate).values(id=1,n=0))
                # H01 uses SQLAlchemy metadata, not a fabricated SQL script digest.
                digest=None
            else:
                digest=sql_file(conn,root,path)
            conn.exec_driver_sql("INSERT INTO ama_h00_migration_receipt VALUES (%s,%s,%s)",(ordinal,name,digest))
        count=assert_schema(conn)
        assert conn.exec_driver_sql("SELECT count(*) FROM ama_h00_migration_receipt").scalar_one()==len(STEPS)
        return count
