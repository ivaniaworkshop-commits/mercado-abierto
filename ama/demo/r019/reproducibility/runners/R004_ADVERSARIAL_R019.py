from pathlib import Path
from playwright.sync_api import sync_playwright
import json,sys,hashlib,os
source,out=map(Path,sys.argv[1:3]);out.mkdir(parents=True,exist_ok=True);raw=source.read_bytes();html=raw.decode('utf-8');digest=hashlib.sha256(raw).hexdigest();findings=[];errors=[];requests=[]
def check(id,desc,observed,detail=None):findings.append({'id':id,'description':desc,'defect_observed':bool(observed),'pass':not bool(observed),'detail':detail})
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(offline=True,viewport={'width':1280,'height':900});p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:requests.append(r.url));p.on('dialog',lambda d:d.accept());p.evaluate("Object.defineProperty(window,'localStorage',{value:{store:{},getItem(k){return this.store[k]??null},setItem(k,v){this.store[k]=String(v)},clear(){this.store={}}}})");p.set_content(html);p.set_default_timeout(4000)
 def click(a,k=None):p.locator(f'[data-act="{a}"]'+(f'[data-id="{k}"]' if k is not None else '')).first.click()
 def nav(s):p.locator(f'[data-view="{s}"]').click()
 nav('buy');click('m-work','buy');p.locator('#story').fill('Borrador sintético no guardado');p.evaluate("window.dispatchEvent(new HashChangeEvent('hashchange'))");check('F01','Pérdida del borrador ante hashchange redundante',p.locator('#story').input_value()!='Borrador sintético no guardado')
 click('login');p.locator('#story').fill('Historia sintética');click('publish');click('r6-confirm');assert p.evaluate('cart().public');click('login');click('unpublish');check('F02','Retiro sin sesión',not p.evaluate('cart().public'))
 nav('sell');p.evaluate('product("p1").stock=0;render()');card=p.locator('article').filter(has=p.get_by_role('heading',name='Cuaderno',exact=True));text=card.inner_text();check('F03','Tarjeta agotada etiquetada disponible',('Producto disponible' in text) or ('Producto agotado' not in text),text)
 nav('buy');click('m-work','buy');check('F04','Producto agotado permanece seleccionado sin decisión',p.evaluate('!!cart().lines.p1||!r5Pending(cart()).some(i=>i.product==="p1"&&i.kind==="OUT_OF_STOCK")'))
 nav('sell');bg=p.locator('button[data-act="add"]').first.evaluate('(el)=>getComputedStyle(el).backgroundImage');import re
 def lum(c):return sum(w*(x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4) for w,x in zip([.2126,.7152,.0722],[i/255 for i in c]))
 colors=[tuple(map(int,x)) for x in re.findall(r'rgb\((\d+),\s*(\d+),\s*(\d+)\)',bg)];ratios=[1.05/(lum(c)+.05) for c in colors];check('F05','Contraste de blanco sobre extremos del gradiente inferior a 4.5:1',not ratios or min(ratios)<4.5,{'gradient':bg,'ratios':ratios});b.close()
receipt={'source_sha256':digest,'findings':findings,'passed':sum(x['pass'] for x in findings),'total':len(findings),'runtime_errors':errors,'external_requests':requests,'scope':'R004 adversarial cases adapted to R019 home and explicit publication confirmation; offline mock storage'};(out/'AMA_R004_ADVERSARIAL_R019.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');print(json.dumps(receipt,ensure_ascii=False,indent=2));sys.exit(receipt['passed']!=receipt['total'] or bool(errors or requests))
