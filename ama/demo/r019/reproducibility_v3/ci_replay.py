"""Read-only suite dispatcher; emit receipt on success or failure. No secret inputs."""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, sys, platform
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
BASE=HERE.parent/'index.html'
EXPECTED='03e2fa8a88ec138fc66f6888fafb31534d46e707a20ce1bbb852e1646109becf'
SUITES=[f'R{i:03}_TEST' for i in range(5,20)]+['PRIVACY_RED','PRIVACY_R020']
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def main():
 p=argparse.ArgumentParser();p.add_argument('suite',choices=SUITES);p.add_argument('output',type=Path);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
 meta={'suite':a.suite,'git_sha':os.environ.get('CI_SHA'),'run_id':os.environ.get('CI_RUN'),'attempt':os.environ.get('CI_ATTEMPT'),'environment':'GITHUB_ACTIONS' if os.environ.get('GITHUB_ACTIONS')=='true' else 'LOCAL','python':platform.python_version(),'status':'ERROR'}
 code=1
 try:
  require(digest(BASE)==EXPECTED,'R019 source mismatch')
  manifest=HERE/'MANIFEST.json';meta['manifest_sha256']=digest(manifest)
  for e in json.loads(manifest.read_text())['files']:
   require(digest(ROOT/e['path'])==e['sha256'],'Manifest mismatch: '+e['path'])
  if meta['environment']=='GITHUB_ACTIONS':require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==meta['git_sha'],'Checkout SHA mismatch')
  from playwright.sync_api import sync_playwright
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox']);meta['browser_version']=browser.version;browser.close()
  if a.suite=='R019_TEST':
   runner=HERE.parent/'AMA_R019_TEST_RUNNER.py';candidate=BASE;args=[str(HERE.parent.parent/'r018/index.html'),str(candidate),str(out/'suite')]
  elif a.suite in ['PRIVACY_RED','PRIVACY_R020']:
   runner=HERE/'PUBLISH_PRIVACY_GATE.py';candidate=BASE if a.suite=='PRIVACY_RED' else HERE.parent.parent/'r020/index.html';args=[str(candidate),str(out/'privacy.json')]
   if a.suite=='PRIVACY_RED':args+=['--expect-baseline',str(HERE/'PUBLISH_PRIVACY_RED.json')]
  else:
   runner=HERE.parent/'reproducibility_v2/run_regressions.py';candidate=BASE;args=[str(ROOT),str(out/'suite'),'--suites',a.suite,'--suite-timeout','300']
  meta.update(source_sha256=digest(candidate),runner_sha256=digest(runner),command=[str(runner.relative_to(ROOT)),*args]);r=subprocess.run([sys.executable,str(runner),*args],cwd=ROOT,timeout=420)
  require(digest(candidate)==meta['source_sha256'],'Source changed during replay')
  meta['exit_code']=r.returncode
  if r.returncode==0:
   if a.suite=='R019_TEST':
    doc=json.loads((out/'suite/AMA_R019_TESTS.json').read_text());require(doc['source_sha256']==EXPECTED and doc['passed']==doc['total']==len(doc['tests'])==28 and all(t['pass'] is True for t in doc['tests']) and not doc.get('runtime_errors') and not doc.get('external_requests'),'R019 receipt invalid')
    meta.update(assertions_passed=28,assertions_total=28)
   elif a.suite.startswith('PRIVACY_'):
    doc=json.loads((out/'privacy.json').read_text());require(doc['source_sha256']==meta['source_sha256'] and doc['total']==len(doc['tests'])==80 and doc['passed']==sum(t['pass'] is True for t in doc['tests']) and not doc.get('runtime_errors') and not doc.get('external_requests'),'Privacy receipt invalid')
    if a.suite=='PRIVACY_RED':require(doc==json.loads((HERE/'PUBLISH_PRIVACY_RED.json').read_text()),'Baseline RED mismatch')
    else:require(doc['passed']==80,'Candidate privacy gate failed')
    meta.update(assertions_passed=doc['passed'],assertions_total=80)
   else:
    doc=json.loads((out/'suite/REPLAY.json').read_text());require(doc['source_sha256']==EXPECTED and doc['selected']==[a.suite] and len(doc['suites'])==1 and doc['passed']==doc['suites'][0]['total'],'Selected replay receipt invalid')
    meta.update(assertions_passed=doc['passed'],assertions_total=doc['suites'][0]['total'])
  meta['status']='BASELINE_RED_REPRODUCED' if r.returncode==0 and a.suite=='PRIVACY_RED' else 'PASS' if r.returncode==0 else 'FAIL';code=r.returncode
  meta['artifacts']=[{'path':str(x.relative_to(out)),'sha256':digest(x)} for x in sorted(out.rglob('*.json')) if x.name!='CI_RECEIPT.json']
 except Exception as e:
  meta['error_type']=type(e).__name__;meta['error']=str(e)[:300]
 finally:
  (out/'CI_RECEIPT.json').write_text(json.dumps(meta,indent=2)+'\n')
 return code
if __name__=='__main__':sys.exit(main())
