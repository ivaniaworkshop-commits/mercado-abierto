'use strict';
(function mountCart(core){
  const root=document.getElementById('mita-guest-cart');
  if(!root)return;
  const rowsNode=document.getElementById('mita-cart-rows'),status=document.getElementById('mita-cart-status'),total=document.getElementById('mita-cart-total');
  let rows=[], revision=0, controller=null, storageOK=true;
  function read(){try{return core.decode(localStorage.getItem(core.KEY));}catch{storageOK=false;return rows;}}
  function write(next){rows=core.normalize(next);try{localStorage.setItem(core.KEY,JSON.stringify(rows));}catch{storageOK=false;}refresh();}
  function message(t){status.textContent=t+(storageOK?'':' · Almacenamiento local no disponible; el carrito puede perderse al salir.');}
  function el(tag,text){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;}
  function button(label,action){const b=el('button',label);b.type='button';b.addEventListener('click',action);return b;}
  function change(id,q){try{write(core.setQuantity(rows,id,q));}catch(e){message(e.message);}}
  async function refresh(){
    const seq=++revision;if(controller)controller.abort();controller=new AbortController();
    const snapshot=rows.slice();rowsNode.replaceChildren();total.textContent='';
    if(!snapshot.length){message('Tu carrito está vacío.');return;}
    message('Consultando disponibilidad y precios…');
    let products=new Map(), failed=false;
    try{
      const query=new URLSearchParams({ids:snapshot.map(x=>x.id).join(',')});
      const response=await fetch('/v1/public/market/cart-items?'+query,{credentials:'omit',cache:'no-store',signal:controller.signal});
      if(!response.ok)throw Error('No disponible');
      const data=await response.json();
      if(!Array.isArray(data.listings))throw Error('Respuesta inválida');
      products=new Map(data.listings.map(p=>[p.id,p]));
    }catch(e){if(seq!==revision)return;failed=true;}
    if(seq!==revision)return;
    let sum=0n,allValid=!failed;
    for(const item of snapshot){
      const product=products.get(item.id),state=core.lineStatus(item,product),line=el('li');
      line.append(el('strong',product?product.name:'Producto no verificado'));
      const input=el('input');input.type='number';input.min='0.001';input.max=String(core.MAX_QTY/1000);input.step=product&&['piece','service'].includes(product.unit)?'1':'0.001';input.value=String(item.quantity_milli/1000);
      input.setAttribute('aria-label','Cantidad de '+(product?product.name:'producto'));
      line.append(' ',input,' ',button('Actualizar',()=>{const q=core.parseQuantity(input.value);if(q===null){message('Introduce una cantidad válida con hasta tres decimales.');return;}change(item.id,q);}), ' ',button('Quitar',()=>change(item.id,0)));
      const minor=core.lineMinor(item,product);
      if(minor===null){allValid=false;line.append(el('p',failed?'No se pudo verificar.':({UNAVAILABLE:'Producto retirado o no publicado.',STOCK:'Existencia insuficiente.',UNIT:'Esta unidad requiere cantidades enteras.',INVALID:'Datos no válidos.'}[state]||'No disponible.')));}
      else{sum+=minor;line.append(el('p',core.money(minor)+' · Importe estimado'));}
      rowsNode.append(line);
    }
    if(allValid)total.textContent='Subtotal estimado: '+core.money(sum);
    message(failed?'No se pudo consultar el catálogo. Tus selecciones siguen guardadas.':allValid?'Carrito actualizado. Los precios y existencias pueden cambiar.':'Revisa los productos no disponibles o cantidades inválidas.');
  }
  rows=read();refresh();
  for(const b of document.querySelectorAll('[data-mita-add]'))b.addEventListener('click',()=>{const id=b.dataset.mitaAdd;const existing=rows.find(r=>r.id===id);const step=Number(b.dataset.mitaStep);if(!Number.isSafeInteger(step)||step<1||step>1000){message('Cantidad no válida.');return;}change(id,(existing?existing.quantity_milli:0)+step);});
  document.getElementById('mita-cart-clear').addEventListener('click',()=>write([]));
  document.getElementById('mita-cart-refresh').addEventListener('click',refresh);
  window.addEventListener('storage',e=>{if(e.key===core.KEY||e.key===null){rows=read();refresh();}});
})((function cartCore(){
  const KEY='mita.guest-cart.v1', MAX_LINES=50, MAX_QTY=1000000000;
  const validId=id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id);
  const validQty=q=>Number.isSafeInteger(q)&&q>=1&&q<=MAX_QTY;
  function normalize(rows){
    if(!Array.isArray(rows))return [];
    const result=[], seen=new Set();
    for(const row of rows){
      if(!row||!validId(row.id)||!validQty(row.quantity_milli)||seen.has(row.id))continue;
      seen.add(row.id);result.push({id:row.id,quantity_milli:row.quantity_milli});
      if(result.length===MAX_LINES)break;
    }
    return result;
  }
  function decode(raw){try{return normalize(JSON.parse(raw||'[]'));}catch{return [];}}
  function setQuantity(rows,id,q){
    if(!validId(id)||!Number.isSafeInteger(q)||q<0||q>MAX_QTY)throw Error('Cantidad inválida');
    const result=normalize(rows).filter(r=>r.id!==id);
    if(q){if(result.length>=MAX_LINES)throw Error('Máximo 50 productos distintos');result.push({id,quantity_milli:q});}
    return result;
  }
  function parseQuantity(raw){
    if(typeof raw!=='string'||!/^\d{1,7}(?:\.\d{1,3})?$/.test(raw))return null;
    const [whole,decimal='']=raw.split('.');
    const q=Number(whole)*1000+Number(decimal.padEnd(3,'0'));
    return validQty(q)?q:null;
  }
  function lineStatus(item,product){
    if(!product)return 'UNAVAILABLE';
    if(!['piece','service','kg','meter'].includes(product.unit)||!Number.isSafeInteger(product.stock_milli)||!Number.isSafeInteger(product.price_minor)||product.price_minor<1)return 'INVALID';
    if(['piece','service'].includes(product.unit)&&item.quantity_milli%1000!==0)return 'UNIT';
    if(item.quantity_milli>product.stock_milli)return 'STOCK';
    return 'OK';
  }
  function lineMinor(item,product){if(lineStatus(item,product)!=='OK')return null;return (BigInt(item.quantity_milli)*BigInt(product.price_minor)+500n)/1000n;}
  function money(minor){return '$'+(minor/100n).toLocaleString('es-MX')+'.'+String(minor%100n).padStart(2,'0')+' MXN';}
  return {KEY,MAX_LINES,MAX_QTY,normalize,decode,setQuantity,parseQuantity,lineStatus,lineMinor,money};
})());
