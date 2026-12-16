"""R020 replay: R019 v2 dispatcher with candidate path/hash changes only; original runners unchanged."""
from pathlib import Path
import argparse,hashlib,json,sys,subprocess
HERE=Path(__file__).resolve().parent.parent/'r019'/'reproducibility_v2'
EXPECTED='c00ddc192974ba70f1aa1631d15494ee2d97a41c49768d5be6310fbdbfc71fca'

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(condition,message):
    if not condition: raise RuntimeError(message)
def main():
    gene=json.loads((HERE/'GENEALOGY.json').read_text()); suites={s['suite']:s for s in gene['suites']}
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('out',type=Path);p.add_argument('--suites',nargs='+',choices=list(suites));p.add_argument('--suite-timeout',type=int,default=180);p.add_argument('--list',action='store_true');a=p.parse_args()
    if a.list:
        print('\n'.join(suites));return
    require(a.suite_timeout>0,'Invalid timeout');selected=a.suites or list(suites);require(len(set(selected))==len(selected),'Duplicate suite')
    candidate=a.root.resolve()/'ama/demo/r020/index.html';require(digest(candidate)==EXPECTED,'Source SHA-256 mismatch')
    # Verify historical evidence bundle and active genealogy inputs before running.
    historic=HERE.parent/'reproducibility'
    for entry in json.loads((historic/'MANIFEST.json').read_text())['files']:
        require(digest(historic/entry['path'])==entry['sha256'],'Historical manifest mismatch: '+entry['path'])
    for entry in json.loads((HERE/'MANIFEST.json').read_text())['files']:
        require(digest(HERE/entry['path'])==entry['sha256'],'Active manifest mismatch: '+entry['path'])
    a.out.mkdir(parents=True,exist_ok=True);rows=[]
    for name in selected:
        spec=suites[name];runner=(HERE/spec['active_runner']).resolve();require(digest(runner)==spec['active_runner_sha256'],'Runner SHA-256 mismatch: '+name)
        folder=a.out/name;folder.mkdir(exist_ok=False);args=[]
        if int(name[1:4])>=13:args=[str(a.root.resolve()/f'ama/demo/r{int(name[1:4])-1:03}/index.html')]
        command=[sys.executable,str(runner),*args,str(candidate),str(folder.resolve())]
        subprocess.run(command,check=True,timeout=a.suite_timeout)
        receipts=[]
        for f in folder.glob('*.json'):
            doc=json.loads(f.read_text());
            if isinstance(doc,dict) and 'tests' in doc:receipts.append((f,doc))
        require(len(receipts)==1,'Missing or ambiguous receipt: '+name);f,r=receipts[0]
        require(r.get('source_sha256',r.get('sha256'))==EXPECTED,'Receipt source mismatch: '+name)
        require(r['passed']==r['total']==len(r['tests'])==spec['assertions_total'] and all(x.get('pass') is True for x in r['tests']),'Assertion mismatch: '+name)
        require(not r.get('runtime_errors') and not r.get('external_requests'),'Runtime/network errors: '+name)
        require(digest(candidate)==EXPECTED,'Source changed during suite')
        rows.append({'suite':name,'passed':r['passed'],'total':r['total'],'regression_assertions':spec['regression_assertions'],'replacement_assertions':spec['replacement_assertions'],'receipt':str(f.relative_to(a.out)),'receipt_sha256':digest(f),'runner_sha256':digest(runner),'source_sha256':EXPECTED})
    report={'source_sha256':EXPECTED,'selected':selected,'all_suites':len(selected)==len(suites),'suites':rows,'passed':sum(x['passed'] for x in rows),'regression_assertions':sum(x['regression_assertions'] for x in rows),'replacement_assertions':sum(x['replacement_assertions'] for x in rows)}
    (a.out/'REPLAY.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
