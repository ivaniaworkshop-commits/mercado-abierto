// Trusted H00 transport: branchHead(name), run(id), compare(a,b) via official GitHub API. No worker-supplied evidence.
function evaluate(pin,e){
 const [worker,tested,snapshot,id]=pin,base="a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",repo="ivaniaworkshop-commits/mercado-abierto",err=[];
 if(!/^H0[1-5]$/.test(worker)||![tested,snapshot].every(x=>/^[a-f0-9]{40}$/.test(x))||!Number.isSafeInteger(id))return {status:"HOLD",errors:["PIN"]};
 const h=worker.toLowerCase(),branch="ama/parallel-c-r001/"+h,p="ama/parallel/r001/"+h+"/",wf=".github/workflows/ama-parallel-"+h+".yml";
 const allowed=x=>typeof x==="string"&&!x.includes("\\")&&!x.split("/").some(s=>!s||s==="."||s==="..")&&(new RegExp("^source/app/rio_pey_codi/ama_"+h+"[^/]*\\.py$").test(x)||[p,"source/app/rio_pey_codi/static/ama/"+h+"/","source/app/tests/ama_"+h+"/"].some(y=>x.startsWith(y))||x===wf);
 const {run,full,delta,lineage,current}=e;
 const ok=(x,a,b)=>x?.base===a&&x.head===b&&x.repository_full_name===repo&&x.merge_base_commit?.sha===a&&x.behind_by===0&&x.too_large!==true&&Number.isInteger(x.total_commits)&&x.total_commits<100&&Array.isArray(x.files)&&x.files.length<300;
 if(run?.id!==id||run.head_sha!==tested||run.head_branch!==branch||run.repository?.full_name!==repo||run.path?.split("@")[0]!==wf||run.status!=="completed"||run.conclusion!=="success")err.push("CI");
 if(!ok(full,base,snapshot)||!full.files.length)err.push("BASE");else if(full.files.some(f=>!allowed(f.filename)||(f.previous_filename&&!allowed(f.previous_filename))||!["added","modified","removed","renamed","copied"].includes(f.status))||!full.files.some(f=>f.filename===p+"HANDOFF.json"&&["added","modified"].includes(f.status)))err.push("PATH");
 if(!ok(delta,tested,snapshot)||delta.files.some(f=>![p+"HANDOFF.json",p+"README.md"].includes(f.filename)||!["added","modified"].includes(f.status)||f.previous_filename))err.push("DELTA");
 if(!/^[a-f0-9]{40}$/.test(current||"")||!ok(lineage,snapshot,current))err.push("LINEAGE");
 return {worker,tested,snapshot,current,run:id,status:err.length?"HOLD":"ISOLATED_EVIDENCE_ADMITTED",errors:err,files:full?.files?.length,delta:delta?.files?.map(f=>f.filename)};
}
async function verify(pin,transport){
 const [worker,tested,snapshot,id]=pin,base="a94779d8820ab8a8e8741e0ea96b7d50ac17f51a",repo="ivaniaworkshop-commits/mercado-abierto",branch="ama/parallel-c-r001/"+worker.toLowerCase();
 try{const current=await transport.branchHead(branch);const compare=(a,b)=>a===b?Promise.resolve({base:a,head:b,repository_full_name:repo,merge_base_commit:{sha:a},behind_by:0,total_commits:0,files:[]}):transport.compare(a,b);const [run,full,delta,lineage]=await Promise.all([transport.run(id),compare(base,snapshot),compare(tested,snapshot),compare(snapshot,current)]);return evaluate(pin,{run,full,delta,lineage,current});}catch(e){return {worker,status:"HOLD",errors:["API:"+String(e)]};}
}
export {verify,evaluate};
