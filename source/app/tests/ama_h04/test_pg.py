"""Local ephemeral PostgreSQL service only; opt-in via H04_PG=1."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from fastapi.testclient import TestClient
from sqlalchemy import select,func
import pytest
from .harness import make_app,orders
from .test_http import open_r,quote,award,send,headers,A,SA,SB,P

@pytest.mark.skipif(os.environ.get("H04_PG")!="1",reason="requires dedicated local CI PostgreSQL")
def test_postgresql_concurrent_awards():
    app,engine,_=make_app("postgresql+psycopg://h04:h04@127.0.0.1:5432/h04_test")
    try:
        with TestClient(app) as c:
            for mode in ("competing","exact_replay"):
                path,r=open_r(c)
                send(c,SA,"POST",path+"/offers",quote(2))
                send(c,SB,"POST",path+"/offers",quote(3,"b"))
                r=send(c,A,"GET",path)
                barrier=Barrier(2)
                def attempt(i):
                    data=award(r,r["offers"][i if mode=="competing" else 0])
                    key=mode+str(i if mode=="competing" else 0)
                    with TestClient(app) as tc:
                        barrier.wait(timeout=10)
                        res=tc.post(P+path+"/accept",json=data,headers=headers(A,key))
                    return res.status_code,res.json()
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results=list(pool.map(attempt,[0,1]))
                assert sorted(s for s,_ in results)==([200,409] if mode=="competing" else [200,200]),results
                if mode=="exact_replay": assert results[0][1]==results[1][1]
                saved=send(c,A,"GET",path)
                assert sum(o["state"]=="ACCEPTED" for o in saved["offers"])==1
        with engine.connect() as s: assert s.scalar(select(func.count()).select_from(orders))==2
    finally:
        engine.dispose()
