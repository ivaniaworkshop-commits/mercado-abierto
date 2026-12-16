"""Boundary checks on exact composed V2 worker blobs with H02 V1 held."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from rio_pey_codi import ama_h01 as h01
from h00_smoke_app import make_smoke_app
from test_composed_checkout import sign, head, new_cart, stock, P, A

def test_unwired_reversal_is_denied_and_v1_checkout_default_closed():
    app,mail,close=make_smoke_app()
    try:
        with TestClient(app,base_url="https://testserver") as a:
            sign(a,mail,"h00-v2-gate")
            p=a.get(A+"/principal").json()
            before=stock(a)
            with app.state.h00_test_sessions.begin() as s:
                with pytest.raises(HTTPException) as e:
                    h01.catalog_ports()["catalog.reverse_consumption"](p,{},s)
                assert e.value.status_code==503
            assert stock(a)==before
            assert a.get(A+"/carts").json()["items"]==[]
    finally:
        close()

def test_h05_v2_reads_with_endpoint_owned_session():
    app,mail,close=make_smoke_app()
    try:
        with TestClient(app,base_url="https://testserver") as a:
            sa=sign(a,mail,"h00-v2-read")
            for route in ("orders","wishes","rfqs"):
                rr=a.get(A+"/"+route)
                assert rr.status_code==200,rr.text
                assert rr.json()["items"]==[]
            assert a.post(A+"/return",json={"target":"CART","cart_id":"unknown"},headers=head(sa)).status_code==404
    finally:
        close()
