import sys,json,os,pathlib,subprocess,hashlib
root=pathlib.Path(__file__).resolve().parent; repo=root.parents[3]
mode=sys.argv[1]; out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
assert mode in ('baseline','candidate')
head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip();assert not os.environ.get('CI_SHA') or head==os.environ['CI_SHA']
for item in json.loads((root/'MANIFEST.json').read_text())['files']:
 b=(repo/item['path']).read_bytes();assert len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256'],item['path']
source=repo/'ama/demo'/('r019' if mode=='baseline' else 'r020')/'index.html'
meta={'head':head,'mode':mode,'run_id':os.environ.get('GITHUB_RUN_ID'),'attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'runner_sha256':hashlib.sha256((root/'PUBLISH_PRIVACY_GATE.py').read_bytes()).hexdigest()}
if not source.exists() and mode=='candidate':
 meta['state']='NOT_EXECUTED_SOURCE_ABSENT';rc=0
else:
 meta['source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
 args=[sys.executable,str(root/'PUBLISH_PRIVACY_GATE.py'),str(source),str(out/'PRIVACY_RECEIPT.json')]
 if mode=='baseline':args+=['--expect-baseline',str(root/'PUBLISH_PRIVACY_RED.json')]
 rc=subprocess.run(args).returncode;meta['state']=('BASELINE_RED_REPRODUCED' if mode=='baseline' else 'CANDIDATE_GREEN') if rc==0 else 'FAIL'
meta['exit_code']=rc;(out/'CI_META.json').write_text(json.dumps(meta,indent=2)+'\n');sys.exit(rc)
