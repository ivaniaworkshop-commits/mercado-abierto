import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { verify } from './admission-v2.mjs';
const repo='ivaniaworkshop-commits/mercado-abierto';
const base='https://api.github.com/repos/'+repo;
const token=process.env.GITHUB_TOKEN;
if(!token || process.env.GITHUB_REPOSITORY!==repo)throw Error('trusted repo/token required');
const manifest=JSON.parse(readFileSync('ama/parallel/r001/h00/COMPOSITION_R006.json','utf8'));
const v1=JSON.parse(readFileSync('ama/parallel/r001/h00/ADMISSION_R002.json','utf8'));
const old=v1.snapshots.find(x=>x.worker==='H02');
if(old.snapshot!==manifest.unchanged_h02.snapshot)throw Error('H02 snapshot mismatch');
const pins=[...manifest.admissions.map(x=>[x.worker.toUpperCase(),x.tested,x.snapshot,x.run]),[old.worker,old.tested,old.snapshot,old.run]];
if(pins.length!==5||new Set(pins.map(x=>x[0])).size!==5)throw Error('pin count');
async function get(path){
 const r=await fetch(base+path,{headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},redirect:'error',signal:AbortSignal.timeout(20000)});
 if(!r.ok)throw Error('GitHub API '+r.status+' '+path);
 return r.json();
}
const transport={
 branchHead:async b=>(await get('/branches/'+encodeURIComponent(b))).commit.sha,
 run:id=>get('/actions/runs/'+id),
 compare:async(a,b)=>{
  const c=await get('/compare/'+a+'...'+b+'?per_page=100&page=1');
  if(!Array.isArray(c.files)||c.files.length>=300||!Array.isArray(c.commits)||c.total_commits>=100||c.commits.length!==c.total_commits)throw Error('compare incomplete');
  return {...c,base:a,head:b,repository_full_name:repo};
 }
};
const rows=[];
for(const pin of pins) rows.push(await verify(pin,transport));
const negative=await verify(pins[0],{...transport,run:async id=>({...await transport.run(id),conclusion:'failure'})});
const checkedSha=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim();
if(checkedSha!==process.env.GITHUB_SHA)throw Error('checkout mismatch');
let blobCount=0;
for(const [worker,tested,snapshot,run] of pins){
 const diff=await transport.compare('a94779d8820ab8a8e8741e0ea96b7d50ac17f51a',snapshot);
 const expected=diff.files.filter(f=>!f.filename.startsWith('.github/workflows/'));
 const selected=manifest.selected_blobs.filter(f=>f.worker===worker.toLowerCase());
 if(expected.length!==selected.length||expected.some(f=>!selected.some(s=>s.path===f.filename&&s.sha===f.sha&&s.snapshot===snapshot)))throw Error('manifest mismatch '+worker);
 for(const f of selected){
  const tree=execFileSync('git',['ls-tree','HEAD','--',f.path],{encoding:'utf8'}).trim();
  if(!tree.startsWith('100644 blob '+f.sha+'\t'+f.path)||tree!=='100644 blob '+f.sha+'\t'+f.path)throw Error('blob mismatch '+f.path);
  blobCount++;
 }
}
const pass=rows.every(r=>r.status==='ISOLATED_EVIDENCE_ADMITTED')&&negative.status==='HOLD'&&negative.errors.includes('CI')&&blobCount===manifest.selected_blobs.length;
mkdirSync('h00-gate-evidence',{recursive:true});
writeFileSync('h00-gate-evidence/receipt.json',JSON.stringify({schema:'AMA_H00_GATE_CI/1',sha:checkedSha,pins:rows,negative_simulated_red:negative,blobCount,pass},null,2)+'\n');
console.log(JSON.stringify({admitted:rows.filter(r=>r.status==='ISOLATED_EVIDENCE_ADMITTED').length,blobCount,negative:negative.status,pass,errors:rows.filter(r=>r.errors.length)},null,2));
if(!pass)process.exitCode=1;
