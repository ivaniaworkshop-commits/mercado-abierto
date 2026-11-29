'use strict';
// Static documented-command reconciliation. No workflow or application execution.
function check(doc,workflow){
  const declared=[...doc.matchAll(/^<!-- ci-contract: (source\/app\/tests\/[A-Za-z0-9_.-]+\.cjs) -->$/gm)].map(m=>m[1]);
  const commands=[...workflow.matchAll(/^[ \t]*(?:run:[ \t]+)?node (source\/app\/tests\/[A-Za-z0-9_.-]+\.cjs)[ \t]*$/gm)].map(m=>m[1]);
  const unique=new Set(declared);
  const missing=declared.filter(x=>!commands.includes(x));
  const undocumented=[...new Set(commands)].filter(x=>!unique.has(x));
  const holds=[];
  if(!declared.length)holds.push("NO_DECLARED_CONTRACTS");
  if(unique.size!==declared.length)holds.push("DUPLICATE_DECLARATIONS");
  if(missing.length)holds.push("DECLARED_COMMAND_MISSING");
  if(undocumented.length)holds.push("UNDOCUMENTED_COMMAND");
  return {status:holds.length?"HOLD":"PASS_STATIC",declared:declared.length,matched:declared.length-missing.length,missing,undocumented,holds,scope:"EXPLICIT_STANDALONE_NODE_COMMANDS_ONLY",workflow_executed:false,functional_tests_executed:false};
}
module.exports={check};
if(require.main===module){const fs=require('node:fs'),path=require('node:path');const root=path.resolve(__dirname,'..');const r=check(fs.readFileSync(path.join(root,'docs/CI_FUNCIONAL_R001.md'),'utf8'),fs.readFileSync(path.join(root,'.github/workflows/mercado-functional-ci.yml'),'utf8'));console.log(JSON.stringify(r,null,2));process.exitCode=r.status==='PASS_STATIC'?0:2;}
