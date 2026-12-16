"use strict";
(function visualH03(){
  "use strict";
  const el=(tag,cls,value)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value!==undefined)n.textContent=String(value);return n;};
  const fmt=n=>new Intl.NumberFormat("es-MX",{style:"currency",currency:"MXN"}).format(Number.isSafeInteger(n)?n/100:0);
  const valid=n=>Number.isSafeInteger(n)&&n>=0;
  const category=row=>{const ids=(row.lines||[]).map(l=>l.offer_id);const cats=new Set(ids.map(i=>i==="test-offer-a"?"Juguetes":i==="test-offer-b"?"Papelería":"General"));return cats.size===1?[...cats][0]:"General";};
  const stateLabels={PRIVATE:"Privado",PUBLISHED_TEST:"Publicado · prueba",PENDING:"Pendiente · reserva",CONFIRMED:"Confirmada · simulación",UNAPPLIED:"No aplicada · conciliación",CANCELLED:"Cancelada · motor",CANCELED:"Cancelada · motor",OPEN:"Caso abierto",DISMISS:"Desestimado",WITHDRAW:"Retirado",REVIEWED:"Revisado",CORRECTED:"Corregido",RESOLVED:"Resuelto"};
  const stateText=s=>stateLabels[s]||String(s||"Sin estado informado");
  const tag=(s)=>el("span","tag "+(s==="PENDING"?"amber":s==="CONFIRMED"||s==="PUBLISHED_TEST"?"green":""),stateText(s));
  const art=(cat)=>{
    const n=el("div","art "+(cat==="Papelería"?"paper":cat==="General"?"general":""));
    const paths=cat==="Papelería"?'<rect x="44" y="29" width="128" height="109" rx="9" fill="#fff5d8" transform="rotate(-9 108 83)"/><path d="M58 42L151 28M64 58L156 44M69 74L160 60M73 90L164 76" stroke="#8aaba7" stroke-width="3"/><path d="M181 17L197 30L121 125L100 136L105 113Z" fill="#df9a43"/><path d="M181 17L197 30L206 19L190 6Z" fill="#0c8069"/>':cat==="Juguetes"?'<rect x="45" y="70" width="68" height="64" rx="10" fill="#e6b35d"/><rect x="112" y="48" width="73" height="86" rx="10" fill="#087c5c"/><circle cx="79" cy="70" r="15" fill="#f5d594"/><circle cx="145" cy="48" r="19" fill="#55b59a"/><path d="M63 102H95M79 86V118" stroke="#fff4d3" stroke-width="8" stroke-linecap="round"/><circle cx="148" cy="94" r="11" fill="#d4efe1"/>':'<path d="M54 41H108Q128 41 128 61V131Q108 111 54 114Z" fill="#fff6d9"/><path d="M202 41H148Q128 41 128 61V131Q148 111 202 114Z" fill="#e4f3ec"/><path d="M69 60H108M69 74H108M148 60H187M148 74H187" stroke="#74988b" stroke-width="4" stroke-linecap="round"/><path d="M128 62V131" stroke="#087c5c" stroke-width="5"/>';
    // Fixed local artwork only. No user data is interpolated into markup.
    n.innerHTML='<svg aria-hidden="true" viewBox="0 0 250 150"><ellipse cx="125" cy="137" rx="100" ry="9" fill="#41765b" opacity=".16"/>'+paths+'</svg>';
    n.append(el("small","", "Foto ilustrativa · IA"));return n;
  };
  function funding(parent,f,target){
    if(!f||![f.pending_minor,f.confirmed_minor,f.unapplied_minor].every(valid)){parent.append(el("p","hint","El motor no informó saldos para esta vista."));return;}
    const line=el("div","money-line");line.append(el("strong","",fmt(f.confirmed_minor)),el("span","",valid(target)?"Meta: "+fmt(target):"Confirmado simulado"));parent.append(line);
    if(valid(target)&&target>0){
      const c=Math.min(100,f.confirmed_minor/target*100),p=Math.min(100-c,f.pending_minor/target*100);
      const meter=el("div","meter");meter.setAttribute("role","img");meter.setAttribute("aria-label","Progreso simulado: confirmado "+fmt(f.confirmed_minor)+", pendiente "+fmt(f.pending_minor)+", meta "+fmt(target));
      const confirmed=el("span","confirmed");confirmed.style.width=c+"%";const pending=el("span","pending");pending.style.width=p+"%";meter.append(confirmed,pending);parent.append(meter,el("p","hint",c.toFixed(0)+"% confirmado simulado · amarillo: reserva pendiente"));
    }
    const grid=el("div","funding-grid");
    for(const [name,value] of [["Pendiente",f.pending_minor],["No aplicado",f.unapplied_minor]]){const cell=el("div","",name);cell.append(el("strong","",fmt(value)));grid.append(cell);}
    parent.append(grid,el("p","hint","Liquidación bancaria: no verificada"));
    if(f.has_open_case)parent.append(el("p","tag amber","Obligaciones en revisión · HOLD"));
  }
  function card(row,{example=false,detail=false,preview=false,onOpen=null}={}){
    const cat=category(row),node=el("article","card"+(example?" sample-card":"")),body=el("div","card-content");
    node.append(art(cat),body);body.append(el("span","tag",example?"Ejemplo · "+cat:preview?"Vista previa privada":cat+" · categoría ilustrativa"),el("h3","",row.title||"Deseo sin título"),el("p","",row.story||""));
    if(detail||preview){body.append(el("p","hint",row.beneficiary==="other"?"Beneficiario genérico: otra persona":"Beneficiario: titular"));
      for(const l of row.lines||[]){const line=el("div","line-item"),left=el("div","");left.append(el("strong","",String(l.qty)+" × "+l.name));if(l.note)left.append(el("p","hint",l.note));line.append(left,el("strong","",fmt(l.qty*l.price_minor)));body.append(line);}
    }
    if(preview){body.append(el("p","money-summary","Meta del carrito: "+fmt(row.target_minor)));}else funding(body,row.funding,row.target_minor);
    if(onOpen){const b=el("button","primary","Ver deseo y aportar");b.type="button";b.onclick=onOpen;body.append(b);}
    if(example)body.append(el("p","hint","Datos ilustrativos. Sin publicación, reserva ni pago."));
    return node;
  }
  const examples=[
    {title:"Biblioteca comunitaria",story:"Materiales de lectura para compartir. Ejemplo narrativo, no una persona ni publicación real.",lines:[{offer_id:"demo-reading"}],target_minor:150000,funding:{confirmed_minor:90000,pending_minor:15000,unapplied_minor:0}},
    {title:"Kit creativo",story:"Un proyecto ficticio de papelería y herramientas para explorar nuevas ideas.",lines:[{offer_id:"test-offer-b"}],target_minor:85000,funding:{confirmed_minor:25000,pending_minor:10000,unapplied_minor:0}},
    {title:"Juguetes para aprender",story:"Una colección ilustrativa para actividades de imaginación y juego.",lines:[{offer_id:"test-offer-a"}],target_minor:120000,funding:{confirmed_minor:0,pending_minor:0,unapplied_minor:0}}
  ];
  let rows=[],cursor=null,query="",marketLoaded=false,marketEpoch=0,entries=[],selectedDetail=null;
  const clear=(id,msg)=>{$(id).replaceChildren(el("p","empty",msg));};
  function renderExamples(){const cat=$("category").value;$("examples").replaceChildren(...examples.filter(r=>cat==="all"||category(r)===cat).map(r=>card(r,{example:true}))); }
  function renderDestinations(lines=[]){const field=$("offer"),old=field.value;field.replaceChildren(new Option("Carrito",""),...lines.map(l=>new Option(l.name,l.offer_id)));if([...field.options].some(o=>o.value===old))field.value=old;}
  function resetSelection(){selectedDetail=null;renderDestinations();clear("detail-card","Selecciona una publicación para ver sus detalles.");clear("preview-card","Solicita una vista previa al motor.");clear("contribution-status","Sin aportación seleccionada.");}
  function renderMarket(){
    const cat=$("category").value,filtered=rows.filter(r=>cat==="all"||category(r)===cat);
    $("results").replaceChildren(...filtered.map(r=>card(r,{onOpen:()=>{
      contextEpoch++;clearRemediation();invalidate();resetSelection();$("wish").value=r.wish_id;revision=r.revision;$("detail").click();
      document.getElementById("ficha").scrollIntoView({block:"start"});
    }})));
    $("market-count").textContent=marketLoaded?filtered.length+" publicaciones cargadas":"Sin consulta";
    $("market-message").textContent=!marketLoaded?"Pulsa Buscar para consultar el motor.":filtered.length?"Publicaciones del sandbox · saldos de prueba informados por H03.":"No hay publicaciones en esta consulta o categoría. Las tarjetas de inspiración no son resultados.";
    $("next-page").hidden=!cursor;
  }
  function renderOwner(items){
    const out=$("owner-cards");out.replaceChildren();
    if(!items.length){out.append(el("p","empty","No hay deseos propios en la consulta."));return;}
    for(const r of items){
      const a=el("article","card"),body=el("div","card-content");a.append(body);body.append(tag(r.state),el("h3","",r.draft?.title||"Deseo propio"),el("p","hint","Revisión "+r.revision+" · consulta privada"));
      funding(body,r.funding,null);const b=el("button","", "Seleccionar borrador propio");b.onclick=()=>{
        contextEpoch++;clearRemediation();invalidate();resetSelection();$("wish").value=r.wish_id;revision=r.revision;
        if(r.draft){$("title").value=r.draft.title||"";$("story").value=r.draft.story||"";$("beneficiary").value=r.draft.beneficiary||"self";$("note").value=r.draft.notes?.["test-offer-a"]||"";$("note-b").value=r.draft.notes?.["test-offer-b"]||"";$("consent").checked=!!r.draft.consent;}
        // The own DTO has no cart_id; never infer it from a wish.
        $("cart").value="";$("cart").placeholder="Introduce el ID del carrito original";
        $("editor").scrollIntoView({block:"start"});
      };body.append(b);out.append(a);
    }
  }
  function showContribution(x){
    const box=$("contribution-status");box.replaceChildren(tag(x.state),el("p","money-summary",valid(x.amount_minor)?fmt(x.amount_minor):"Importe no informado"),el("p","hint",x.state==="PENDING"?"Reserva pendiente. No liquidada.":x.state==="CONFIRMED"?"Confirmación exclusivamente simulada; liquidación no verificada.":x.state==="UNAPPLIED"?"Movimiento no aplicado, sujeto a conciliación. No es devolución.":"Estado informado por el motor; no acredita liquidación bancaria."));
    const id=x.contribution_id||x.id;
    if(typeof id==="string"){$("receipt-id").value=id;}
  }
  function record(action,x){
    if(!x||x.error)return;
    if(!["draft","publish","withdraw","review","pay","receipt","lookup-receipt","report","review-excess","return-excess","observe-excess","dismiss","moderate"].includes(action))return;
    const item={action,state:x.state||x.review?.execution||"Respuesta recibida",amount:x.amount_minor,revision:x.revision};
    entries.unshift(item);entries=entries.slice(0,20);const a=$("activity");a.replaceChildren(...entries.map(e=>{
      const row=el("div","activity-row");row.append(el("strong","",e.action+" · "+stateText(e.state)),el("span","",valid(e.amount)?fmt(e.amount)+" · prueba":Number.isInteger(e.revision)?"Revisión "+e.revision:"Sin importe informado"));return row;
    }));
  }
  const moneySummary=()=>{const n=Number($("amount").value);$("amount-summary").textContent=valid(n)&&n>0?"Importe a reservar: "+fmt(n)+" · sin liquidación bancaria":"Introduce un importe positivo en centavos.";};
  let busy=false, editorEpoch=0;
  function wrap(id){
    const node=$(id),original=node?.onclick;if(typeof original!=="function")return;
    node.onclick=async e=>{
      if(busy)return;
      busy=true;const before=contextEpoch,actor=currentActor(),selected=wid(),editAt=editorEpoch;
      try{
        await original.call(node,e);
        if(before!==contextEpoch||actor!==currentActor())return;
        let x;try{x=JSON.parse($("output").textContent);}catch{return;}
        if(x.error){
          if(id==="detail"){clear("detail-card","No se pudo consultar la publicación. "+x.error);selectedDetail=null;}
          if(id==="preview"){token=null;$("publish").disabled=true;clear("preview-card","Vista previa denegada o no disponible.");}
          if(id==="list"){rows=[];cursor=null;marketLoaded=true;renderMarket();$("market-message").textContent="Consulta no disponible. "+x.error;}
          if(id==="own")clear("owner-cards","Consulta privada no disponible.");
          if(id==="pay")$("contribution-status").append(el("p","tag amber","Confirmación no realizada: "+x.error));
          return;
        }
        if(id==="list"){rows=Array.isArray(x.items)?x.items:[];cursor=x.next_cursor;query=$("search").value;marketEpoch++;marketLoaded=true;renderMarket();}
        if(id==="detail"){selectedDetail=x;renderDestinations(x.lines||[]);$("detail-card").replaceChildren(card(x,{detail:true}));}
        if(id==="draft"){clear("preview-card","Borrador guardado. Solicita nueva vista previa.");$("cart").placeholder="";}
        if(id==="preview"&&x.snapshot){if(editAt!==editorEpoch){invalidatePreview();}else $("preview-card").replaceChildren(card(x.snapshot,{detail:true,preview:true}));}
        if(id==="publish"){clear("preview-card","Publicación confirmada por el motor. Actualiza el mercado para verla.");rows=[];cursor=null;marketLoaded=false;renderMarket();}
        if(id==="own"&&Array.isArray(x.items)){if(selected!==wid())resetSelection();renderOwner(x.items);}
        if(id==="review"||id==="pay"||id==="receipt"){showContribution(x);if(selectedDetail&&selected===wid()&&id!=="receipt")$("detail-card").append(el("p","hint","Saldos de la consulta anterior: pulsa Ver detalle para actualizar."));}
        if(id==="withdraw"){resetSelection();rows=[];cursor=null;marketLoaded=false;renderMarket();clear("owner-cards","Publicación retirada. Consulta Mis deseos para actualizar obligaciones.");}
        record(id,x);
      }finally{busy=false;}
    };
  }
  // Use the existing client request/authorization adapter; omit blank notes so a B-only cart does not inherit an invalid A key.
  bind("draft",async()=>{clearRemediation();invalidate();const notes={};for(const [id,offer] of [["note","test-offer-a"],["note-b","test-offer-b"]]){const value=$(id).value;if(value.trim())notes[offer]=value;}const x=await api("/draft",{expected_revision:revision,cart_id:$("cart").value,title:$("title").value,story:$("story").value,beneficiary:$("beneficiary").value,consent:$("consent").checked,notes});$("wish").value=x.wish_id;return x;});
  ["draft","preview","publish","withdraw","own","list","detail","review","pay","receipt","report","observe-excess","review-excess","return-excess","reconcile","dismiss","moderate","cases"].forEach(wrap);
  $("category").addEventListener("change",()=>{renderMarket();renderExamples();});
  $("next-page").onclick=async()=>{
    if(busy||!cursor)return;
    busy=true;const epoch=marketEpoch,actor=currentActor(),next=cursor;
    try{const x=await api("/list?query="+encodeURIComponent(query)+"&cursor="+encodeURIComponent(next));if(epoch!==marketEpoch||actor!==currentActor())return;rows=[...new Map([...rows,...x.items].map(r=>[r.wish_id,r])).values()];cursor=x.next_cursor;renderMarket();}
    catch(e){$("market-message").textContent="No se pudo cargar la página siguiente.";}
    finally{busy=false;}
  };
  $("amount").addEventListener("input",moneySummary);
  for(const b of document.querySelectorAll("[data-amount]"))b.onclick=()=>{$("amount").value=b.dataset.amount;moneySummary();};
  function invalidatePreview(){editorEpoch++;token=null;$("publish").disabled=true;clear("preview-card","Campos modificados. Guarda el borrador y solicita otra vista previa.");}
  for(const id of ["cart","title","story","beneficiary","note","note-b","consent"]){
    $(id).addEventListener("input",()=>{if(id==="beneficiary")$("consent").checked=false;invalidatePreview();});
  }
  for(const b of document.querySelectorAll("[data-story]"))b.onclick=()=>{$("story").value=b.dataset.story;invalidatePreview();};
  $("sample-note").onclick=()=>{$("note").value="Nota ficticia";invalidatePreview();};
  $("wish").addEventListener("input",()=>{resetSelection();$("receipt-id").value="";});
  $("actor").addEventListener("change",()=>{if(!fixtureMode)return;marketEpoch++;rows=[];cursor=null;marketLoaded=false;entries=[];resetSelection();$("receipt-id").value="";$("wish").value="";$("cart").value="test-cart-a";$("title").value="Deseo de ejemplo";$("story").value="Proyecto de lectura de ejemplo";$("beneficiary").value="self";$("note").value="";$("note-b").value="";$("consent").checked=false;$("activity").replaceChildren(el("p","","Sin eventos de esta sesión."));clear("owner-cards","Consulta privada de la identidad actual.");renderMarket();});
  $("lookup-receipt").onclick=async()=>{
    if(busy)return;const id=$("receipt-id").value.trim(),wish=wid();if(!id||!wish){$("contribution-status").append(el("p","hint","Selecciona un deseo e introduce el ID de tu contribución."));return;}
    busy=true;const epoch=contextEpoch,actor=currentActor();
    try{const x=await api("/"+encodeURIComponent(wish)+"/receipt/"+encodeURIComponent(id));if(epoch!==contextEpoch||actor!==currentActor())return;output(x);showContribution(x);record("lookup-receipt",x);}
    catch(e){if(epoch===contextEpoch&&actor===currentActor()){output({error:e.message});clear("contribution-status","Comprobante no disponible para esta identidad.");}}
    finally{busy=false;}
  };
  // Do not initiate writes or infer authentication on load.
  renderExamples();renderMarket();moneySummary();
})();
