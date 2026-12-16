"""Functional E2E using actual HTTP origin and native browser localStorage.
No injected app state, no mock storage, no real transactions."""
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright, expect
import hashlib,json,os,sys
source,out=map(Path,sys.argv[1:3]);out.mkdir(parents=True,exist_ok=True)
rows=[];errors=[];outside=[];dialogs=[]
def check(name,cond):
    rows.append(dict(name=name,passed=bool(cond)));print(name,'PASS' if cond else 'FAIL',flush=True)
    if not cond: raise AssertionError(name)
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(source.parent.resolve())))
Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/index.html'
error=None
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    ctx=b.new_context(viewport={'width':1280,'height':900})
    ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(url.split('/index.html')[0]+'/') else (outside.append('EXTERNAL'),route.abort()))
    p=ctx.new_page();p.set_default_timeout(7000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
    def act(a,k=None,scope=None):
        loc=(scope or p).locator('button[data-act="'+a+'"]'+('' if k is None else '[data-id="'+str(k)+'"]'))
        loc.first.click()
    def route(h):
        expect(p.locator('#app')).to_have_attribute('data-destination',h)
    def stored():
        return p.evaluate("JSON.parse(localStorage.getItem('ama.demo.r001'))")
    def shot(n):p.screenshot(path=str(out/(n+'.png')),full_page=True)
    name='Producto ficticio F2E AMA'
    p.goto(url);route('#inicio');check('01 native HTTP origin and home',p.url.startswith(url) and p.locator('h1').inner_text()=='AMA · Mercado Abierto')
    check('01a direct seller entry visible on home',p.get_by_role('button',name='Mi tienda · Alta de productos').is_visible())
    p.get_by_role('button',name='Mi tienda · Alta de productos').click();route('#mi-espacio/deseo-vender')
    act('activate');check('02 guest cannot activate seller',not stored()['seller'] and p.locator('#productName').count()==0)
    p.locator('#account').click();act('activate')
    check('03 demo seller activated',stored()['logged'] and stored()['seller'] and p.locator('#productName').is_visible())
    shot('01-seller-form')
    initial=len(stored()['catalog'])
    p.fill('#productName',name);p.fill('#productPrice','12.345');p.fill('#productStock','5');act('listing')
    check('04 invalid fractional price denied',len(stored()['catalog'])==initial)
    p.fill('#productName',name);p.fill('#productPrice','125.50');p.fill('#productStock','5');p.select_option('#productUnit','paquete');p.select_option('#productCategory','Juguetes');p.fill('#productDescription','Descripción ficticia del artículo para el recorrido completo.');act('listing')
    products=[x for x in stored()['catalog'] if x['name']==name]
    check('05 create product once',len(products)==1 and len(stored()['catalog'])==initial+1)
    prod=products[0];pid=prod['id'];check('06 exact cents stock and published',prod['price']==12550 and prod['stock']==5 and prod['published'])
    check('06a product metadata persisted',prod['unit']=='paquete' and prod['category']=='Juguetes' and prod['description']=='Descripción ficticia del artículo para el recorrido completo.')
    check('07 seller visible product',p.get_by_text(name,exact=True).is_visible())
    check('07a success notice',p.locator('#notice').inner_text()=='Producto publicado en el mercado de ejemplo.')
    shot('02-created-product')
    p.reload();route('#mi-espacio/deseo-vender')
    check('08 native reload persists product',any(x['id']==pid for x in stored()['catalog']) and p.get_by_text(name,exact=True).is_visible())
    p.locator('#account').click();p.locator('[data-view="sell"]').click();route('#mercado/deseo-vender')
    p.fill('#marketTerm',name);act('m-filter')
    check('09 guest public market finds new product',p.get_by_text(name,exact=True).is_visible() and not stored()['logged'])
    shot('03-public-market')
    act('m-product',pid);route('#producto/'+pid)
    check('10 public product detail',p.locator('#r11-name').inner_text()==name and '125.50' in p.locator('#r11-price').inner_text() and '5 unidades' in p.locator('#r11-stock').inner_text())
    check('10a public product metadata',p.locator('#r11-description').inner_text()==prod['description'] and p.locator('#r11-detail').get_by_text('Unidad: paquete',exact=True).is_visible() and p.locator('#r11-detail').get_by_text('Juguetes',exact=True).is_visible())
    p.locator('[data-view="buy"]').click();act('m-work','buy');route('#mi-espacio/deseo-comprar')
    p.fill('#newCart','Carrito ficticio F2E');act('new')
    cartid=stored()['active'];check('11 new empty cart',next(x for x in stored()['carts'] if x['id']==cartid)['lines']=={})
    p.locator('[data-view="sell"]').click();p.fill('#marketTerm',name);act('m-filter');act('m-product',pid)
    act('r12-open',pid);p.select_option('#r12-cart',cartid);p.fill('#r12-qty','2');act('r12-confirm')
    check('12 add quantity via public product',next(x for x in stored()['carts'] if x['id']==cartid)['lines']=={pid:2})
    check('13 adding does not reserve stock',next(x for x in stored()['catalog'] if x['id']==pid)['stock']==5)
    p.locator('[data-view="buy"]').click();act('m-work','buy');route('#mi-espacio/deseo-comprar')
    check('14 editor renders selected product',p.get_by_text(name,exact=True).is_visible())
    p.locator('#account').click()
    act('checkout',cartid);check('15 no checkout without explicit logistics',len(stored()['orders'])==0)
    p.get_by_text('Alternativas logísticas · simulador',exact=True).click()
    act('r8-choose','0')
    c=next(x for x in stored()['carts'] if x['id']==cartid);plan=c.get('deliveryPlan')
    check('16 selected logistics and total',plan is not None and plan['total']==25100+plan['cost'])
    shot('04-cart-logistics')
    act('checkout',cartid)
    s=stored();orders=[x for x in s['orders'] if x.get('cartId')==cartid]
    check('17 one simulated order',len(orders)==1 and orders[0]['total']==plan['total'])
    check('18 stock decremented and cart cleared',next(x for x in s['catalog'] if x['id']==pid)['stock']==3 and next(x for x in s['carts'] if x['id']==cartid)['lines']=={})
    check('19 order visible in buyer history',p.get_by_text('Carrito ficticio F2E',exact=True).count()>=1)
    shot('05-order-history')
    p.reload();route('#mi-espacio/deseo-comprar');act('tab','orders')
    check('20 order persists after real reload',len([x for x in stored()['orders'] if x.get('cartId')==cartid])==1 and p.get_by_text('Carrito ficticio F2E',exact=True).count()>=1)
    p.locator('[data-view="sell"]').click();act('m-work','sell');act('activate')
    check('21 seller sees same remaining inventory',next(x for x in stored()['catalog'] if x['id']==pid)['stock']==3 and p.get_by_text(name,exact=True).is_visible())
    tile=p.locator('article').filter(has=p.get_by_text(name,exact=True));tile.locator('summary').click();p.fill('#r15-stock-'+pid,'8');act('r15-save',pid)
    check('22 seller stock edit persisted',next(x for x in stored()['catalog'] if x['id']==pid)['stock']==8)
    p.locator('[data-view="sell"]').click();p.fill('#marketTerm',name);act('m-filter');act('m-product',pid)
    check('23 buyer sees updated stock', '8 unidades' in p.locator('#r11-stock').inner_text())
    p.set_viewport_size({'width':375,'height':812});check('24 mobile no horizontal overflow',p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
    shot('06-mobile-product')
    check('25 no payment or external request',not outside and not stored()['receipts'])
    check('26 no browser JS errors',not errors)
    b.close()
except Exception as ex:
 error=type(ex).__name__+': '+str(ex)[:600]
 print('F2E_ERROR '+error,flush=True)
finally:
 server.shutdown()
 report=dict(schema='AMA_F2E_SELLER_BUYER/1',source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),mode='native localStorage, real localhost HTTP, UI clicks only; same browser demo session, not independent accounts',passed=sum(r['passed'] for r in rows),executed=len(rows),expected=30,rows=rows,error=error,runtime_errors=errors,external_requests=outside)
 (out/'F2E_RECEIPT.json').write_text(json.dumps(report,indent=2)+'\n')
 print('AMA_F2E_RECEIPT '+json.dumps(report),flush=True)
sys.exit(0 if report['passed']==report['expected'] and not error else 1)
