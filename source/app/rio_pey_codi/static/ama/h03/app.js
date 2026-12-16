"use strict";
const $=id=>document.getElementById(id), prefix="/api/ama/v1/wish";
let revision=0, token=null, cid=null;
const wid=()=>$("wish").value.trim();
const path=tail=>"/"+encodeURIComponent(wid())+tail;
const output=x=>$("output").textContent=JSON.stringify(x,null,2);
function invalidate(){token=null;cid=null;$("publish").disabled=true;$("pay").disabled=true;}
async function api(route,body){
  const headers={"X-H03-Test-CSRF":"test-only"};
  if($("actor").value)headers["X-H03-Test-Actor"]=$("actor").value;
  let init={headers};
  if(body!==undefined){headers["Content-Type"]="application/json";headers["Idempotency-Key"]=crypto.randomUUID();init.method="POST";init.body=JSON.stringify(body);}
  const r=await fetch(prefix+route,init),x=await r.json();
  if(!r.ok)throw new Error(r.status+" "+JSON.stringify(x.detail));
  return x;
}
function bind(id, fn){$(id).onclick=async()=>{try{let x=await fn();if(x&&Number.isInteger(x.revision))revision=x.revision;output(x);}catch(e){output({error:e.message});}};}
$("actor").onchange=()=>{invalidate();revision=0;$("detail-view").textContent="";$("output").textContent="";$("results").replaceChildren();};
$("wish").oninput=()=>{invalidate();revision=0;};
bind("draft",async()=>{invalidate();let x=await api("/draft",{expected_revision:revision,cart_id:$("cart").value,title:$("title").value,story:$("story").value,beneficiary:$("beneficiary").value,consent:$("consent").checked,notes:{"test-offer-a":$("note").value}});$("wish").value=x.wish_id;return x;});
bind("preview",async()=>{let x=await api(path("/preview"));token=x.preview_token;$("publish").disabled=false;return x;});
bind("publish",async()=>{let x=await api(path("/publish"),{expected_revision:revision,preview_token:token,confirm:true});invalidate();return x;});
bind("own",async()=>{let x=await api("/list?scope=own");if(x.items.length===1){let a=x.items[0];$("wish").value=a.wish_id;revision=a.revision;}return x;});
bind("list",async()=>{let x=await api("/list?query="+encodeURIComponent($("search").value));$("results").replaceChildren();for(const item of x.items){let b=document.createElement("button");b.textContent=item.title;b.onclick=()=>{invalidate();$("wish").value=item.wish_id;revision=item.revision;$("detail").click();};$("results").append(b);}return x;});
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
