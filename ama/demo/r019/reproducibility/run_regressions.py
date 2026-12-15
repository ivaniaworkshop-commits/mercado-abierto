from pathlib import Path
import sys,subprocess,hashlib,json
root=Path(sys.argv[1]).resolve(); out=Path(sys.argv[2]).resolve(); out.mkdir(parents=True,exist_ok=True)
here=Path(__file__).resolve().parent
candidate=root/'ama/demo/r019/index.html'
expected="03e2fa8a88ec138fc66f6888fafb31534d46e707a20ce1bbb852e1646109becf"
assert hashlib.sha256(candidate.read_bytes()).hexdigest()==expected, 'R019 source mismatch'
manifest=json.loads((here/'MANIFEST.json').read_text())
for entry in manifest['files']:
    p=here/entry['path']; assert hashlib.sha256(p.read_bytes()).hexdigest()==entry['sha256'],entry['path']
config=json.loads((here/'AMA_R019A_CORRECTED_SUMMARY.json').read_text())
for s in config['regressions']:
    name=s['suite']; folder=out/name;folder.mkdir(exist_ok=True)
    args=[]
    if name in ['R013_TEST','R014_TEST','R015_TEST','R016_TEST','R017_TEST','R018_TEST']:
        n=int(name[1:4])-1;args=[str(root/f'ama/demo/r{n:03}/index.html')]
    subprocess.run([sys.executable,str(here/'runners'/f'{name}.py'),*args,str(candidate),str(folder)],check=True)
    receipts=[json.loads(p.read_text()) for p in folder.glob('*.json') if isinstance(json.loads(p.read_text()),dict) and 'tests' in json.loads(p.read_text())]
    assert len(receipts)==1 and receipts[0].get('source_sha256',receipts[0].get('sha256'))==expected and receipts[0]['passed']==receipts[0]['total']==s['total'],name
print('419 regression assertions PASS with candidate SHA-256',expected)
