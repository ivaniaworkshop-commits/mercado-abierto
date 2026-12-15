from playwright.sync_api import sync_playwright
from pathlib import Path
import json, sys, os, hashlib
source=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('index.html')
output=Path(sys.argv[2]) if len(sys.argv)>2 else Path.cwd()
output.mkdir(parents=True,exist_ok=True)
source_bytes=source.read_bytes(); source_sha256=hashlib.sha256(source_bytes).hexdigest(); src=source_bytes.decode("utf-8"); results=[]
def check(name, fn):
 try: assert fn();results.append({'name':name,'pass':True})
 except Exception as e: results.append({'name':name,'pass':False,'error':str(e)[:500]})
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
 ctx=browser.new_context(viewport={'width':1280,'height':900},offline=True); page=ctx.new_page();errors=[];network=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:network.append(r.url));page.on('dialog',lambda d:d.accept())
 page.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.__s?.[k]??null,setItem:(k,v)=>{(window.__s??={})[k]=v}}})")
 page.evaluate("window.__AMA_QA__=true");page.set_content(src);page.wait_for_timeout(100)
 act=lambda a,k=None:page.locator('button[data-act="'+a+'"]'+('' if k is None else '[data-id="'+k+'"]')).first.click()
 nav=lambda s:page.locator('[data-view="'+s+'"]').click()
 personal=lambda s:act('m-work',s)
 state=lambda expr:page.evaluate(expr)
 def lab(k,price='',stock=''):
  page.locator('details').filter(has_text='Laboratorio de inventario y precios').locator('summary').click() if not page.locator('#r5-lab-product').is_visible() else None
  page.select_option('#r5-lab-product',k);page.fill('#r5-lab-price',str(price));page.fill('#r5-lab-stock',str(stock));act('r5-lab')
 nav('buy');check('market buy entry',lambda:page.locator('h1').inner_text()=='Mercado · Deseo comprar')
 for section,slug in [('sell','deseo-vender'),('rfq','deseo-cotizar'),('buy','deseo-comprar')]:
  nav(section);check('independent '+section,lambda slug=slug:page.locator('#app').get_attribute('data-destination')=='#mercado/'+slug)
 personal('buy');check('editor',lambda:page.locator('#r5-goal').is_visible());page.fill('#story','Borrador de prueba sin publicar');page.evaluate("window.dispatchEvent(new HashChangeEvent('hashchange'))");check('F01 redundant navigation',lambda:page.locator('#story').input_value()=='Borrador de prueba sin publicar')
 nav('sell');nav('buy');personal('buy');check('F01 draft after market switch',lambda:page.locator('#story').input_value()=='Borrador de prueba sin publicar')
 page.fill('#r5-goal','Equipo ficticio');page.fill('#r5-budget','500');page.fill('#r5-notes','Nota privada ficticia');act('r5-meta');check('metadata and budget',lambda:state("cart().meta.goal==='Equipo ficticio'&&cart().meta.budget===50000&&cart().meta.notes==='Nota privada ficticia'"))
 page.locator('details').filter(has_text='Nota, prioridad y sustitución').first.locator('summary').click();page.fill('#r5-note-p1','Nota artículo ficticia');page.select_option('#r5-prio-p1','2');act('r5-line','p1');check('line note and priority',lambda:state("cart().meta.lineNotes.p1==='Nota artículo ficticia'&&cart().meta.priority.p1===2"));page.select_option('#r5-sort','priority');act('r5-sort');check('sort priority',lambda:state("cart().meta.sort==='priority'&&r5Order(cart())[0][0]==='p1'"))
 # replace p1 (2) with p5, then test publication
 page.locator('details').filter(has_text='Nota, prioridad y sustitución').first.locator('summary').click();page.select_option('#r5-replace-p1','p5');act('r5-replace','p1');check('replace preserves quantity',lambda:state("!cart().lines.p1&&cart().lines.p5===2"))
 act('publish','c1');check('publish requires login',lambda:state('!cart().public&&!cart().previewToken') and page.locator('#r6-preview-box').count()==0);act('login');page.fill('#story','Historia sintética pública');act('publish','c1');act('r6-confirm','c1');check('publish history',lambda:state("cart().public&&cart().story==='Historia sintética pública'&&!cart().storyDraft"));nav('buy');check('private notes not exposed',lambda:'Nota privada ficticia' not in page.locator('#app').inner_text() and 'Equipo ficticio' not in page.locator('#app').inner_text());personal('buy');act('login');act('unpublish','c1');check('F02 logout unpublish rejected',lambda:state('cart().public'));act('login');act('unpublish','c1');check('F02 logged owner can unpublish',lambda:state('!cart().public'))
 # price increase: c1 has 1 lamp, 2 macetas. fund lamp in public first
 page.fill('#story','Deseo ficticio para el laboratorio');act('publish','c1');act('r6-confirm','c1');nav('buy');page.select_option('#target-c1','p2');page.fill('#amount-c1','100');act('contribute','c1');check('funded simulated',lambda:state('cart().paid.p2===10000'));personal('buy');before=state('total(cart())');lab('p2',price=500);check('reprice increases cart objective',lambda:state('total(cart())')==before+8000);check('repricing preserves confirmed',lambda:state('cart().paid.p2===10000&&cart().priceEvents.at(-1).previous===42000'))
 check('minor units exact and invalid fractions rejected',lambda:state("positive('0.01')===1&&positive('0.001')===null&&positive('0')===null&&positive('1.23')===123&&positive('1e3')===null"))
 # Decrease below confirmed amount: preserve funds, create issue, pause; isolate this test in seed wish w2.
 lab('p1',price=10);check('price decrease below confirmed held',lambda:state("S.wishes.find(x=>x.id==='w2').paid.p1===17000&&!S.wishes.find(x=>x.id==='w2').public&&r5Pending(S.wishes.find(x=>x.id==='w2')).some(i=>i.kind==='PRICE_EXCESS')"))
 # stock zero: all affected carts and wishes, no loss of ledger, pause
 lab('p2',stock=0);check('F04 removed funded stock line',lambda:state('!cart().lines.p2&&cart().paid.p2===10000&&r5Pending(cart()).some(i=>i.product==="p2"&&i.confirmed===10000)'));check('funded stock paused',lambda:state('!cart().public&&cart().pausedByInventory'));check('stock removal idempotent',lambda:state("(r5Reconcile(),r5Reconcile(),r5Pending(cart()).filter(i=>i.product==='p2'&&i.kind==='OUT_OF_STOCK').length===1)"));check('F04 user action notice',lambda:'Conciliación requerida' in page.locator('#app').inner_text());nav('sell');tile=page.locator('article.tile').filter(has=page.locator('h3',has_text='Lámpara de escritorio'));check('F03 stock label',lambda:'Producto agotado' in tile.inner_text() and 'Producto disponible' not in tile.inner_text());nav('buy');check('paused wish not public',lambda:'Deseo ficticio para el laboratorio' not in page.locator('#app').inner_text());personal('buy');act('publish','c1');check('pending issue prevents republish',lambda:state('!cart().public&&!cart().previewToken&&r5Pending(cart()).length>0') and page.locator('#r6-preview-box').count()==0);act('duplicate','c1');check('duplicate no ledger no issues',lambda:state('!cart().public&&paid(cart())===0&&!cart().issues'));# create independent unfunded out of stock test
 page.fill('#newCart','Carrito sin aportes');act('new');nav('sell');act('add','p4');nav('buy');personal('buy');lab('p4',stock=0);check('unfunded remove and decision',lambda:state('!cart().lines.p4&&r5Pending(cart()).length===1'));issue=state('r5Pending(cart())[0].id');page.select_option('#r5-issue-'+issue,'p1');act('r5-resolve-issue',issue);check('unfunded replacement resolved',lambda:state('cart().lines.p1===1&&r5Pending(cart()).length===0'));# budget isolation
 check('metadata independent',lambda:state("r5Metadata(cart()).goal===''&&S.carts.find(x=>x.id==='c1').meta.goal==='Equipo ficticio'"))
 # other workspaces and public markets regression
 nav('rfq');personal('rfq');page.fill('#rfqName','Solicitud R005');page.fill('#rfqText','Ejemplo sintético');act('rfqnew');nav('rfq');check('new RFQ appears',lambda:'Solicitud R005' in page.locator('#app').inner_text());nav('sell');personal('sell');act('activate');page.fill('#productName','Producto R005');page.fill('#productPrice','123');page.fill('#productStock','5');act('listing');nav('sell');check('new product appears',lambda:'Producto R005' in page.locator('#app').inner_text());
 # contrast check actual computed gradient endpoint
 bg=page.locator('button[data-act="add"]').first.evaluate('(el)=>getComputedStyle(el).backgroundImage');check('F05 dark primary endpoints',lambda:'rgb(8, 106, 108)' in bg and 'rgb(20, 60, 80)' in bg)
 check('no runtime errors',lambda:not errors);check('no external requests',lambda:not network)
 # mobile six views
 page.set_viewport_size({'width':375,'height':812})
 for sec in ['buy','sell','rfq']:
  nav(sec);check('mobile market '+sec,lambda:state('document.documentElement.scrollWidth<=innerWidth'));personal(sec);check('mobile workspace '+sec,lambda:state('document.documentElement.scrollWidth<=innerWidth'))
 page.screenshot(path=str(output/'ama_r005_mobile.png'),full_page=False)
 browser.close()
result={'source_sha256':source_sha256,'tests':results,'passed':sum(x['pass'] for x in results),'total':len(results),'runtime_errors':errors,'external_requests':network,'method':'Chromium offline, HTML set_content, mock localStorage; synthetic data'}
(output/'AMA_R005_TESTS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False,indent=2))

if result["passed"]!=result["total"]: raise SystemExit(1)
