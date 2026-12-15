import json, subprocess, pathlib, sys, os
root=pathlib.Path(__file__).resolve().parent
out=pathlib.Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True)
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
assert git('rev-parse','--is-shallow-repository')=='false', 'Full history required'
head=git('rev-parse','HEAD'); assert not os.environ.get('CI_SHA') or head==os.environ['CI_SHA']
rows=[]
for s in json.loads((root/'HISTORICAL_PROVENANCE.json').read_text())['suites']:
 if 'path' not in s: continue
 path=s['path']; additions=git('log','--reverse','--format=%H','--diff-filter=A',head,'--',path).splitlines()
 expected=s['commit']; actual_blob=git('rev-parse',f'{expected}:{path}')
 parent=git('rev-parse',expected+'^'); missing=subprocess.run(['git','cat-file','-e',f'{parent}:{path}'],capture_output=True).returncode!=0
 ok=additions==[expected] and parent==s['parent_commit'] and missing and actual_blob==s['blob']
 rows.append(dict(suite=s['suite'],path=path,expected=expected,additions=additions,blob=actual_blob,parent=parent,parent_path_absent=missing,pass_=ok))
report=dict(head=head,run_id=os.environ.get('GITHUB_RUN_ID'),attempt=os.environ.get('GITHUB_RUN_ATTEMPT'),full_history=True,passed=sum(x['pass_'] for x in rows),total=len(rows),checks=rows)
(out/'HISTORY_RECEIPT.json').write_text(json.dumps(report,indent=2)+'\n');print(report['passed'],report['total']);sys.exit(0 if report['passed']==report['total']==12 else 1)
