from pathlib import Path
from playwright.sync_api import sync_playwright
import json, hashlib, sys, os
src=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('AMA_DEMO_R009.html')
out=Path(sys.argv[2]) if len(sys.argv)>2 else src.parent;out.mkdir(parents=True,exist_ok=True)
results=[];errors=[];requests=[]
def check(name,ok):
 results.append({'name':name,'pass':bool(ok)}); print(name,bool(ok),flush=True)
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
 pg=b.new_context(offline=True,viewport={'width':1280,'height':900}).new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('request',lambda r:requests.append(r.url));pg.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.__s?.[k]??null,setItem:(k,v)=>{(window.__s??={})[k]=v}}})")
 pg.set_content(src.read_text());pg.wait_for_timeout(100)
 def dest(route): pg.wait_for_function('(route)=>document.getElementById("app").dataset.destination===route',arg=route);return pg.evaluate('location.hash')==route
 def home():pg.locator('#home-nav').click();return dest('#inicio')
 def select(k):pg.locator('[data-home-market="'+k+'"] button').click()
 check('default independent public homepage',dest('#inicio') and pg.locator('h1').inner_text()=='AMA · Mercado Abierto' and pg.title()=='AMA | Inicio' and not pg.evaluate('S.logged'))
 check('exactly three distinct destinations',pg.locator('[data-home-market]').count()==3 and pg.locator('[data-home-market]').evaluate_all('(xs)=>xs.map(x=>x.dataset.homeMarket).join(",")')=='buy,sell,rfq')
 check('original brand retained',pg.locator('#app .hero svg').count()==1 and pg.locator('[data-home-market] svg').count()==3)
 check('active home indicator',pg.locator('#home-nav').get_attribute('aria-current')=='page' and pg.locator('[data-view].active').count()==0)
 pg.evaluate('cart().name="PRIVADO-MARCADOR";cart().meta.notes="SECRETO-SINTETICO";render()')
 check('private cart information not projected', 'PRIVADO-MARCADOR' not in pg.locator('#app').inner_text() and 'SECRETO-SINTETICO' not in pg.locator('#app').inner_text())
 for key,slug,label in [('buy','deseo-comprar','Deseo comprar'),('sell','deseo-vender','Deseo vender'),('rfq','deseo-cotizar','Deseo cotizar')]:
  select(key);check('home opens '+key,dest('#mercado/'+slug) and pg.locator('h1').inner_text()=='Mercado · '+label and pg.locator('[data-view="'+key+'"]').get_attribute('aria-current')=='page');check('return from '+key,home())
 select('sell');dest('#mercado/deseo-vender');pg.fill('#marketTerm','cuaderno');pg.locator('[data-act="m-filter"]').click();home();select('sell');dest('#mercado/deseo-vender');check('market filter survives home round trip',pg.locator('#marketTerm').input_value()=='cuaderno');home()
 select('rfq');dest('#mercado/deseo-cotizar');pg.go_back();check('browser back restores home',dest('#inicio'));pg.go_forward();check('browser forward restores market',dest('#mercado/deseo-cotizar'));home()
 pg.evaluate('location.hash="#ruta-inexistente"');check('unknown route safely falls back to home',dest('#inicio'));pg.evaluate('location.hash="#mi-espacio/deseo-comprar"');check('direct workspace link preserved',dest('#mi-espacio/deseo-comprar') and pg.locator('[data-act="m-goto"][data-id="buy"]').count()>0);home()
 check('private state retained',pg.evaluate('cart().name==="PRIVADO-MARCADOR"&&cart().meta.notes==="SECRETO-SINTETICO"'))
 pg.set_viewport_size({'width':375,'height':812});check('mobile home no horizontal overflow',pg.evaluate('document.documentElement.scrollWidth<=innerWidth'));pg.screenshot(path=str(out/'AMA_R009_HOME_MOBILE.png'),full_page=True)
 check('no page errors',not errors);check('no external requests',not requests);b.close()
result={'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'tests':results,'passed':sum(x['pass'] for x in results),'total':len(results),'runtime_errors':errors,'external_requests':requests,'method':'Chromium offline, exact HTML set_content, mock localStorage; synthetic data'}
(out/'AMA_R009_TESTS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False));sys.exit(result['passed']!=result['total'])
