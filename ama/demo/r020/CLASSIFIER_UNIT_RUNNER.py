"""Reproducible pure classifier and exact notice-oracle tests on the checked-out HTML.
No UI state or synthetic values in receipts. Browser integration tests are separate."""
from pathlib import Path
import ast, hashlib, json, os, sys
from playwright.sync_api import sync_playwright
from notice_guard import expected_notice, valid_notice
html,out=map(Path,sys.argv[1:3]);here=Path(__file__).resolve().parent
gate=here/'PUBLISH_PRIVACY_GATE.py'
assigns={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(gate.read_text()).body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {'BAD','GOOD','EXTRA_BAD','EXTRA_GOOD'}}
cases=[]
for key in ['BAD','EXTRA_BAD']:
    cases.extend((name,value,category) for category,name,value in assigns[key])
for key in ['GOOD','EXTRA_GOOD']:
    cases.extend((name,value,None) for name,value in assigns[key])
contract=json.loads((here/'AMA_PUBLISH_ACCEPTANCE_R020.json').read_text())
cases.extend((t['name'],t['synthetic'],t['category'] if t['expect']=='reject' else None) for t in contract['additional_cases'])
cases.extend([
    ('folio_then_unlabelled','Folio 0012345678. 01 2345 6789','telephone'),
    ('isbn_then_pairs','ISBN 0306406152. 00.12.34.56.78','telephone'),
    ('folio_then_tel','Folio 0012345678. Tel. 00.1234.5678','telephone'),
    ('price_then_pairs','Precio $125.50. 01-23-45-67-89','telephone'),
    ('mixed_email','Precio $125.50 MXN. Contacto persona@example.invalid','email'),
    ('mixed_date','Entrega 2026-12-15. Tel. 55-0000-0000','telephone'),
    ('mixed_curp','ISBN 978-0-306-40615-7. XXXX000101HNEXXX00','curp')])
assert len(cases)==64 and len({n for n,_,_ in cases})==64
raw=html.read_bytes();s=raw.decode('utf-8')
start=s.index('function r20Category(');end=s.index('function r20Finding(',start)
fn=s[start:end].strip();rows=[]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],headless=True,args=['--no-sandbox'])
    pg=b.new_page()
    for name,value,want in cases:
        got=pg.evaluate('([source,value]) => (0,eval)("("+source+")")(value)',[fn,value])
        rows.append(dict(name=name,expected=want,actual=got,passed=got==want))
    b.close()
msg=expected_notice('story','telephone')
mutations=[('exact_notice',msg,True),('raw_echo',msg+' ００１２３４５６７８',False),('normalized_echo',msg+' 0012345678',False),('partial_echo',msg+' 5678',False),('arabic_echo',msg+' ٠٠١٢٣٤٥٦٧٨',False),('wrong_field',expected_notice('title','telephone'),False),('wrong_category',expected_notice('story','email'),False)]
oracle=[dict(name=n,expected=w,actual=valid_notice(v,'story','telephone'),passed=valid_notice(v,'story','telephone')==w) for n,v,w in mutations]
report=dict(schema='AMA_R020B_UNIT/1',source_sha256=hashlib.sha256(raw).hexdigest(),classifier_function_sha256=hashlib.sha256(fn.encode()).hexdigest(),runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),fixture_source_sha256=hashlib.sha256(gate.read_bytes()).hexdigest(),contract_sha256=hashlib.sha256((here/'AMA_PUBLISH_ACCEPTANCE_R020.json').read_bytes()).hexdigest(),oracle_sha256=hashlib.sha256((here/'notice_guard.py').read_bytes()).hexdigest(),classifier_pass=sum(x['passed'] for x in rows),classifier_total=len(rows),oracle_pass=sum(x['passed'] for x in oracle),oracle_total=len(oracle),classifier=rows,notice_oracle=oracle)
out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2)+'\n')
print('R020B_UNIT_RECEIPT '+json.dumps({k:v for k,v in report.items() if k not in ['classifier','notice_oracle']}),flush=True)
sys.exit(0 if all(x['passed'] for x in rows+oracle) else 1)
