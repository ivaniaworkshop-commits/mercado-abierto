"use strict";
const $=id=>document.getElementById(id), prefix="/api/ama/v1/wish";
let revision=0, token=null, cid=null, remediationSelection=null, contextEpoch=0;
const fixtureMode=document.querySelector('meta[name="h03-fixture-mode"]')?.content==="test-only";
let sessionPrincipal=null, sessionError=null;
const currentActor=()=>fixtureMode?$("actor").value:(sessionPrincipal?.user_id||"");
const currentRoles=()=>fixtureMode?(currentActor()==="test-operator"?["OPERATOR"]:currentActor()?["BUYER"]:[]):(sessionPrincipal?.roles||[]);
const isOps=()=>currentRoles().includes("OPERATOR");
const isBuyer=()=>currentRoles().includes("BUYER");
const wid=()=>$("wish").value.trim();
const path=tail=>"/"+encodeURIComponent(wid())+tail;
const output=x=>$("output").textContent=JSON.stringify(x,null,2);
function invalidate(){token=null;cid=null;$("publish").disabled=true;$("pay").disabled=true;}
async function api(route,body){
  await principalReady;
  if(sessionError)throw sessionError;
  const headers={};
  if(fixtureMode){headers["X-H03-Test-CSRF"]="test-only";if(currentActor())headers["X-H03-Test-Actor"]=currentActor();}
  else if(body!==undefined){
    if(!sessionPrincipal?.is_authenticated)throw new Error("401 session_required");
    const csrf=document.querySelector('meta[name="csrf-token"]')?.content;
    if(!csrf)throw new Error("403 csrf_token_required");
    headers["X-CSRF-Token"]=csrf;
  }
  let init={headers,credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){headers["Content-Type"]="application/json";headers["Idempotency-Key"]=crypto.randomUUID();init.method="POST";init.body=JSON.stringify(body);}
  const r=await fetch(prefix+route,init),x=await r.json();
  if(!r.ok)throw new Error(r.status+" "+JSON.stringify(x.detail));
  return x;
}
function bind(id, fn){$(id).onclick=async()=>{const epoch=contextEpoch;try{let x=await fn();if(epoch!==contextEpoch)return;if(x&&Number.isInteger(x.revision))revision=x.revision;output(x);}catch(e){if(epoch===contextEpoch)output({error:e.message});}};}
$("actor").onchange=()=>{if(!fixtureMode)return;contextEpoch++;clearRemediation();remediationRole();invalidate();revision=0;$("detail-view").textContent="";$("output").textContent="";$("results").replaceChildren();};
$("wish").oninput=()=>{contextEpoch++;clearRemediation();invalidate();revision=0;};
bind("draft",async()=>{clearRemediation();invalidate();let x=await api("/draft",{expected_revision:revision,cart_id:$("cart").value,title:$("title").value,story:$("story").value,beneficiary:$("beneficiary").value,consent:$("consent").checked,notes:{"test-offer-a":$("note").value}});$("wish").value=x.wish_id;return x;});
bind("preview",async()=>{let x=await api(path("/preview"));token=x.preview_token;$("publish").disabled=false;return x;});
bind("publish",async()=>{let x=await api(path("/publish"),{expected_revision:revision,preview_token:token,confirm:true});invalidate();return x;});
bind("own",async()=>{let x=await api("/list?scope=own");if(x.items.length===1){let a=x.items[0];clearRemediation();invalidate();$("wish").value=a.wish_id;revision=a.revision;}return x;});
bind("list",async()=>{let x=await api("/list?query="+encodeURIComponent($("search").value));$("results").replaceChildren();for(const item of x.items){let b=document.createElement("button");b.textContent=item.title;b.onclick=()=>{contextEpoch++;clearRemediation();invalidate();$("wish").value=item.wish_id;revision=item.revision;$("detail").click();};$("results").append(b);}return x;});
bind("detail",async()=>{let x=await api(path(""));$("detail-view").textContent=JSON.stringify(x,null,2);return x;});
bind("review",async()=>{let x=await api(path("/review"),{expected_revision:revision,amount_minor:Number($("amount").value),offer_id:$("offer").value||null});cid=x.contribution_id;$("origin").value=cid;$("pay").disabled=false;return x;});
bind("pay",async()=>{let x=await api(path("/pay"),{expected_revision:revision,contribution_id:cid,confirm:true});$("pay").disabled=true;return x;});
bind("receipt",()=>api(path("/receipt/"+encodeURIComponent(cid||""))));
bind("withdraw",async()=>{let x=await api(path("/withdraw"),{expected_revision:revision});invalidate();$("detail-view").textContent="";return x;});
bind("report",async()=>{let x=await api(path("/report"),{expected_revision:revision,reason:"OTHER"});$("case").value=x.case_id;return x;});
bind("cases",()=>api("/ops/cases"));
for(const [id,decision] of [["dismiss","DISMISS"],["moderate","WITHDRAW"]])bind(id,()=>api(path("/moderate"),{expected_revision:revision,case_id:$("case").value,decision}));

bind("reconcile",()=>api(path("/reconcile")));
bind("observe-excess",async()=>{let x=await api(path("/excess"),{expected_revision:revision,contribution_id:$("origin").value,movement_id:$("movement").value,amount_minor:Number($("excess").value)});$("case").value=x.case_id;return x;});
for(const [id,decision] of [["review-excess","REVIEW_REASSIGNMENT"],["return-excess","RETURN_REQUESTED"]])bind(id,()=>api(path("/excess-review"),{expected_revision:revision,case_id:$("case").value,decision,amount_minor:Number($("excess").value),target_offer_id:$("target").value,consent:$("excess-consent").checked}));

function clearRemediation(){
  remediationSelection=null;
  $("remediation-items").replaceChildren();
  $("remediation-selected").textContent="";
  $("remediation-review").disabled=true;
  $("remediation-revalidate").disabled=true;
}
function remediationRole(){
  const ops=isOps(),buyer=isBuyer();
  $("remediation-panel").hidden=!(ops||buyer);
  $("remediation-ops").hidden=$("remediation-review").hidden=!ops;
  $("remediation-owner").hidden=$("remediation-revalidate").hidden=!buyer;
}
async function remediationAction(fn){
  const epoch=contextEpoch,actor=currentActor();
  try{
    const x=await fn();
    if(epoch!==contextEpoch||actor!==currentActor())return;
    output(x);
    if(Number.isInteger(x.revision))revision=x.revision;
    return x;
  }catch(e){if(epoch===contextEpoch&&actor===currentActor())output({error:e.message});}
}
function showRemediation(x){
  clearRemediation();
  for(const row of x.items){
    const b=document.createElement("button");
    b.textContent=row.state+" · "+row.reason+" · "+row.wish_id;
    b.disabled=!Number.isInteger(row.wish_revision);
    b.onclick=()=>{
      invalidate();$("wish").value=row.wish_id;revision=row.wish_revision;remediationSelection=row;
      $("remediation-selected").textContent=row.id+" · "+row.state+" · revisión "+revision;
      $("remediation-review").disabled=row.state!=="OPEN"||!isOps();
      $("remediation-revalidate").disabled=row.state!=="CORRECTED"||!isBuyer();
    };
    $("remediation-items").append(b);
  }
}
$("remediation-scan").onclick=async()=>{clearRemediation();await remediationAction(()=>api("/ops/remediation/scan",{}));};
$("remediation-queue").onclick=async()=>{clearRemediation();const x=await remediationAction(()=>api("/ops/remediation"));if(x)showRemediation(x);};
$("remediation-own").onclick=async()=>{clearRemediation();const x=await remediationAction(()=>api(path("/remediation")));if(x)showRemediation(x);};
for(const [id,action] of [["remediation-review","review"],["remediation-revalidate","revalidate"]]){
  $(id).onclick=async()=>{
    const row=remediationSelection;
    if(!row||row.wish_id!==wid())return;
    const route=path("/remediation/"+encodeURIComponent(row.id)+"/"+action);
    const rev=row.wish_revision;
    clearRemediation();invalidate();
    await remediationAction(()=>api(route,{expected_revision:rev}));
  };
}
$("actor").closest("label").hidden=!fixtureMode;
$("actor").disabled=!fixtureMode;
remediationRole();
async function loadPrincipal(){
  if(fixtureMode)return;
  try{
    const r=await fetch("/api/ama/v1/account/principal",{credentials:"same-origin",cache:"no-store"});
    if(r.status===401){$("session-status").textContent="Invitado · sin sesión autenticada";return;}
    if(!r.ok)throw new Error(r.status+" principal_unavailable");
    const p=await r.json();
    if(p.is_authenticated!==true||typeof p.user_id!=="string"||!p.user_id||!Array.isArray(p.roles)||!p.roles.every(x=>typeof x==="string"))throw new Error("503 invalid_principal");
    sessionPrincipal=p;
    $("session-status").textContent="Sesión autenticada · "+p.roles.join(", ");
  }catch(e){sessionError=e;$("session-status").textContent="Autoridad no disponible";output({error:e.message});}
  finally{remediationRole();}
}
const principalReady=loadPrincipal();
