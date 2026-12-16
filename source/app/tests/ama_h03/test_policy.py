"""Re-use frozen privacy cases without importing the historical browser runner."""
import ast
import json
import pytest
from pathlib import Path
from rio_pey_codi.ama_h03 import privacy_category, ledger, build_read_ports
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError
from ama_h03.test_h03 import env, publish, get, post, A,B,O

ROOT=Path(__file__).resolve().parents[4]
GATE=ROOT/"ama/demo/r020/PUBLISH_PRIVACY_GATE.py"
def corpus():
    assignments={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(GATE.read_text()).body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {"BAD","GOOD","EXTRA_BAD","EXTRA_GOOD"}}
    cases=[(name,value,cat) for k in ("BAD","EXTRA_BAD") for cat,name,value in assignments[k]]
    cases += [(name,value,None) for k in ("GOOD","EXTRA_GOOD") for name,value in assignments[k]]
    contract=json.loads((GATE.parent/"AMA_PUBLISH_ACCEPTANCE_R020.json").read_text())
    cases += [(x["name"],x["synthetic"],x["category"] if x["expect"]=="reject" else None) for x in contract["additional_cases"]]
    cases += [("folio_then_unlabelled","Folio 0012345678. 01 2345 6789","telephone"),
        ("isbn_then_pairs","ISBN 0306406152. 00.12.34.56.78","telephone"),
        ("folio_then_tel","Folio 0012345678. Tel. 00.1234.5678","telephone"),
        ("price_then_pairs","Precio $125.50. 01-23-45-67-89","telephone"),
        ("mixed_email","Precio $125.50 MXN. Contacto persona@example.invalid","email"),
        ("mixed_date","Entrega 2026-12-15. Tel. 55-0000-0000","telephone"),
        ("mixed_curp","ISBN 978-0-306-40615-7. XXXX000101HNEXXX00","curp")]
    assert len(cases)==64
    return cases
@pytest.mark.parametrize("name,value,expected",corpus(),ids=[x[0] for x in corpus()])
def test_privacy_classifier(name,value,expected):
    assert privacy_category(value)==expected

def test_excess_hold_payer_and_replay(env):
    app,c,_=env
    w,rev=publish(c)
    x=post(c,f"/{w}/review",{"expected_revision":rev,"amount_minor":1000},B).json()
    y=post(c,f"/{w}/pay",{"expected_revision":x["revision"],"contribution_id":x["contribution_id"],"confirm":True},B).json()
    body={"expected_revision":y["revision"],"contribution_id":x["contribution_id"],"movement_id":"sim-extra-1","amount_minor":500}
    assert post(c,f"/{w}/excess",body,B).status_code==403
    e=post(c,f"/{w}/excess",body,O,"movement")
    assert e.status_code==200,e.text
    assert post(c,f"/{w}/excess",body,O,"movement").json()==e.json()
    d={"expected_revision":e.json()["revision"],"case_id":e.json()["case_id"],"amount_minor":500,"consent":True,"decision":"REVIEW_REASSIGNMENT","target_offer_id":"test-offer-b"}
    assert post(c,f"/{w}/excess-review",d,A).status_code==403
    assert post(c,f"/{w}/excess-review",{**d,"consent":False},B).status_code==422
    z=post(c,f"/{w}/excess-review",d,B)
    assert z.status_code==200,z.text
    assert z.json()["review"]["execution"]=="HOLD"
    assert z.json()["review"]["alternative"]=="RETURN_REQUESTED"
    ob=get(c,"/obligations/test-cart-a").json()
    assert ob=={"pending_minor":0,"confirmed_minor":1000,"unapplied_minor":500,"has_open_case":True}
    q=get(c,f"/{w}/reconcile?order_id=test-order-a")
    assert q.status_code==200,q.text
    assert q.json()["order"]["state"]=="DRAFT"
    with app.state.factory() as s:
        p={"user_id":A,"is_authenticated":True,"roles":["BUYER"]}
        ports=build_read_ports(session_factory=app.state.factory)
        assert ports["wishes.obligations"](p,{"cart_id":"test-cart-a"},s)==ob
        assert len(ports["wishes.list"](p,{"scope":"public"},s)["items"])==1
    with pytest.raises(DBAPIError):
        with app.state.factory.begin() as s:
            s.execute(update(ledger).values(amount_minor=1))
