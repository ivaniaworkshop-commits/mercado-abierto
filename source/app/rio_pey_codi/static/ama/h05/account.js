"use strict";
const prefix="/api/ama/v1/account";
let csrf="";
const $=id=>document.getElementById(id);
const result=value=>{$("result").textContent=JSON.stringify(value,null,2);};
const status=value=>{$("status").textContent=value;};
async function api(path,{method="GET",body,write=false}={}){
  const headers={"Accept":"application/json"};
  if(body!==undefined) headers["Content-Type"]="application/json";
  if(csrf && method!=="GET") headers["X-CSRF-Token"]=csrf;
  if(write) headers["Idempotency-Key"]=crypto.randomUUID();
  const response=await fetch(path,{method,headers,credentials:"same-origin",cache:"no-store",body:body===undefined?undefined:JSON.stringify(body)});
  const value=await response.json();
  if(!response.ok){if(response.status===401){csrf="";$("account").hidden=true;$("auth").hidden=false;$("result").textContent="";}throw Error("HTTP "+response.status);}
  return value;
}
async function refresh(){
  const me=await api("/v1/auth/me");
  csrf=me.csrf_token;
  const identity=await api(prefix+"/principal");
  const operator=identity.roles.length===1 && identity.roles[0]==="OPERATOR";
  for(const node of $("account").querySelectorAll("form,[data-view]")){
    node.hidden=operator ? node.dataset.view!=="ops" && node.dataset.view!=="security" : node.dataset.view==="ops";
  }
  const profile=await api(prefix+(operator?"/ops":"/profile"));
  $("account").hidden=false;$("auth").hidden=true;result(profile);status("Cuenta autenticada");
}
function form(id,handler){
  $(id).addEventListener("submit",async event=>{
    event.preventDefault();
    const data=Object.fromEntries(new FormData(event.currentTarget,event.submitter));
    try{await handler(data);event.target.reset();}
    catch(error){status(error.message);}
  });
}
for(const [id,endpoint] of Object.entries({signup:"signup",verify:"verify-email",login:"login","reset-request":"reset-request","reset-confirm":"reset-confirm"})){
  form(id,async data=>{
    const value=await api("/v1/auth/"+endpoint,{method:"POST",body:data});
    if(id==="login"||id==="verify"){csrf=value.csrf_token;await refresh();}
    else{status(value.status);result({status:value.status});if(id==="reset-confirm"){csrf="";$("account").hidden=true;$("auth").hidden=false;}}
  });
}
document.querySelectorAll("[data-view]").forEach(button=>button.addEventListener("click",async()=>{try{result(await api(prefix+"/"+button.dataset.view));status("Consulta completada");}catch(error){status(error.message);}}));
form("order",async data=>{result(await api(prefix+"/orders/"+encodeURIComponent(data.identifier)));status("Pedido propio");});
form("address",async data=>{result(await api(prefix+"/addresses",{method:"POST",body:data,write:true}));status("Dirección guardada");});
form("address-change",async data=>{
  const path=prefix+"/addresses/"+encodeURIComponent(data.identifier);
  const expected_revision=Number(data.expected_revision);
  if(data.mode==="delete"){
    if(!confirm("¿Eliminar esta dirección ficticia?"))return;
    result(await api(path,{method:"DELETE",body:{expected_revision},write:true}));
    status("Dirección eliminada");
  }else{
    result(await api(path,{method:"PUT",body:{label:data.label,destination:data.destination,expected_revision},write:true}));
    status("Dirección actualizada");
  }
});
form("support",async data=>{result(await api(prefix+"/support",{method:"POST",body:data,write:true}));status("Solicitud registrada");});
form("return",async data=>{if(!data.cart_id)delete data.cart_id;result(await api(prefix+"/return",{method:"POST",body:data}));status("Selección recuperada; sin ejecutar");});
$("logout").addEventListener("click",async()=>{try{await api("/v1/auth/logout",{method:"POST"});csrf="";$("account").hidden=true;$("auth").hidden=false;$("result").textContent="";status("Sesión cerrada");}catch(error){status(error.message);}});
refresh().catch(()=>status("Inicia sesión para consultar tu cuenta"));
