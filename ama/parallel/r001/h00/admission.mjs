// Structural screening only. Verify evidence inputs externally.
function admit(i){
 const base="a94779d8820ab8a8e8741e0ea96b7d50ac17f51a", errors=[];
 if(!/^H0[1-5]$/.test(i?.worker||""))return {status:"HOLD",errors:["WORKER"]};
 const h=i.worker.toLowerCase(), allowed=p=>typeof p==="string"&&!p.includes("\\")&&!p.split("/").some(x=>!x||x==="."||x==="..")&&(new RegExp("^source/app/rio_pey_codi/ama_"+h+"[^/]*\\.py$").test(p)||["source/app/rio_pey_codi/static/ama/"+h+"/","source/app/tests/ama_"+h+"/","ama/parallel/r001/"+h+"/"].some(x=>p.startsWith(x))||p===".github/workflows/ama-parallel-"+h+".yml");
 if(i.branch!=="ama/parallel-c-r001/"+h)errors.push("BRANCH");
 if(i.merge_base_sha!==base||i.behind_by!==0)errors.push("ANCESTRY");
 const sha=x=>typeof x==="string"&&/^[0-9a-f]{40}$/.test(x);
 if(!sha(i.head_sha)||i.head_sha===base||!sha(i.handoff_head)||(i.head_sha!==i.handoff_head&&i.receipt_only_delta_verified!==true))errors.push("HEAD");
 if(i.complete_compare!==true)errors.push("INCOMPLETE_DIFF");
 if(!Array.isArray(i.files)||!i.files.length)errors.push("EMPTY_DIFF");
 else {for(const f of i.files){if(!allowed(f.filename)|| (f.previous_filename&&!allowed(f.previous_filename))||!["added","modified","removed","renamed","copied"].includes(f.status))errors.push("PATH_OR_STATUS:"+f.filename);}if(!i.files.some(f=>f.filename==="ama/parallel/r001/"+h+"/HANDOFF.json"&&["added","modified"].includes(f.status)))errors.push("HANDOFF");}
 return {status:errors.length?"HOLD":"STRUCTURAL_PASS_ONLY",errors};
}
export { admit };
