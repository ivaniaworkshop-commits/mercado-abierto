from pathlib import Path
from playwright.sync_api import sync_playwright
import hashlib,json,sys,os,difflib
before,after,out=map(Path,sys.argv[1:4]);out.mkdir(parents=True,exist_ok=True)
results=[];comparison=[];errors=[];requests=[]
def check(name,ok):
 results.append({'name':name,'pass':bool(ok)});print(name,bool(ok),flush=True)
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
 def load(f,qa=False):
  pg=b.new_context(offline=True,viewport={'width':1280,'height':900}).new_page();pg.set_default_timeout(4000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('request',lambda r:requests.append(r.url));pg.on('dialog',lambda d:d.accept());pg.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.__s?.[k]??null,setItem:(k,v)=>{(window.__s??={})[k]=v}}})");pg.evaluate('(qa)=>window.__AMA_QA__=qa',qa);pg.set_content(f.read_text());pg.wait_for_timeout(100);return pg
 def act(a,k=None):pg.locator('button[data-act="'+a+'"]'+('' if k is None else '[data-id="'+k+'"]')).first.click()
 def nav(s):pg.locator('[data-view="'+s+'"]').click()
 def work(s):nav(s);act('m-work',s)
 def ev(s):return pg.evaluate(s)
 def forge(a,k=''):pg.evaluate('([a,k])=>{const b=document.createElement("button");b.dataset.act=a;b.dataset.id=k;document.body.append(b);b.click();b.remove()}',[a,k])
 def publish():
  work('sell');act('login');act('activate');pg.fill('#productName','Artículo ficticio R015');pg.fill('#productPrice','125.50');pg.fill('#productStock','8');act('listing');return ev('S.catalog.find(x=>x.name==="Artículo ficticio R015").id')
 def openedit(k):pg.locator('#r15-price-'+k).locator('xpath=ancestor::details').locator('summary').click()
 def setedit(k,price=None,stock=None,unit=None,pub=None):
  if price is not None:pg.fill('#r15-price-'+k,price)
  if stock is not None:pg.fill('#r15-stock-'+k,stock)
  if unit is not None:pg.select_option('#r15-unit-'+k,unit)
  if pub is not None:pg.select_option('#r15-pub-'+k,pub)
 def sel(k):return 'product('+json.dumps(k)+')'
 for f in [before,after]:
  pg=load(f);work('buy');lab=pg.locator('#r5-lab-product').count();k=publish();control=pg.locator('#r15-price-'+k).count()
  if control:openedit(k);setedit(k,'139.75','6');act('r15-save',k)
  item=ev(sel(k));comparison.append({'source':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'buyer_lab_count':lab,'seller_edit_control':control,'price_minor':item['price'],'stock':item['stock'],'pass':lab==0 and control==1 and item['price']==13975 and item['stock']==6});pg.context.close()
 check('RED old buyer lab visible and seller edit absent',not comparison[0]['pass']);check('GREEN new normal buyer lab absent and seller edit functional',comparison[1]['pass'])
 pg=load(after);work('buy');check('normal buyer lab hidden',pg.locator('#r5-lab-product').count()==0);old=ev('JSON.stringify(S.catalog)');forge('r5-lab');check('forged lab action denied',ev('JSON.stringify(S.catalog)')==old and 'aislado' in pg.locator('#notice').inner_text());forge('activate');check('buyer cannot activate seller outside seller workspace',not ev('S.seller'))
 k=publish();item=sel(k);check('new seller offer published with stable ownership',ev(item+'.ownerId==="demo-seller"&&'+item+'.published&&'+item+'.offerRevision===1'));check('foreign seed offer not editable',pg.locator('#r15-price-p1').count()==0);old=ev('JSON.stringify(product("p1"))');forge('r15-save','p1');check('foreign edit action denied',ev('JSON.stringify(product("p1"))')==old)
 openedit(k);setedit(k,'139.75','6');act('r15-save',k);check('price and stock edited in exact minor units',ev(item+'.price===13975&&'+item+'.stock===6'));check('history and revision recorded',ev(item+'.offerRevision===2&&'+item+'.offerHistory[0].price===12550'));check('same stable offer identity',ev('S.catalog.filter(x=>x.id==='+json.dumps(k)+').length===1'))
 openedit(k);act('r15-save',k);check('unchanged save idempotent',ev(item+'.offerRevision===2')); # same form may stay open after no-op
 if not pg.locator('#r15-price-'+k).is_visible():openedit(k)
 setedit(k,'139.751');act('r15-save',k);check('fractional cent rejected',ev(item+'.price===13975&&'+item+'.offerRevision===2'))
 if not pg.locator('#r15-price-'+k).is_visible():openedit(k)
 setedit(k,'139.75','1.5');act('r15-save',k);check('fractional stock rejected',ev(item+'.stock===6'))
 if not pg.locator('#r15-price-'+k).is_visible():openedit(k)
 setedit(k,'150','5');ev(item+'.stock=7');act('r15-save',k);check('stale edit token rejects mutation',ev(item+'.price===13975&&'+item+'.stock===7') and 'modificada' in pg.locator('#notice').inner_text());ev('render()');openedit(k);setedit(k,'139.75','6');act('r15-save',k)
 work('buy');act('tab','catalog');pg.fill('#search','Artículo ficticio R015');act('search');check('buyer catalog reads seller price and stock','139.75' in pg.locator('#r10-results').inner_text() and '6 disponibles' in pg.locator('#r10-results').inner_text());act('add',k);check('cart uses same offer id and price',ev('cart().lines['+json.dumps(k)+']===1&&'+item+'.price===13975'));old=ev('JSON.stringify('+item+')');forge('r15-save',k);check('seller role in buyer route cannot edit offer',ev('JSON.stringify('+item+')')==old);check('buyer editor lacks QA lab even with seller role',pg.locator('#r5-lab-product').count()==0)
 work('sell');openedit(k);setedit(k,'149.25','5');act('r15-save',k);check('seller change propagated to cart observation',ev('S.carts.find(c=>c.id==="c1").catalogChanges.some(e=>e.product==='+json.dumps(k)+'&&e.currentPrice===14925)'));openedit(k);setedit(k,pub='no');act('r15-save',k);check('withdrawal retains physical stock and history',ev('!'+item+'.published&&'+item+'.stock===5&&'+item+'.offerHistory.length>=3'));check('withdrawal blocks affected cart with explicit incident',ev('S.carts.find(c=>c.id==="c1").issues.some(i=>i.kind==="OFFER_WITHDRAWN"&&i.state==="OPEN"&&i.product==='+json.dumps(k)+')'));check('withdrawal preserves cart reference',ev('S.carts.find(c=>c.id==="c1").lines['+json.dumps(k)+']===1'))
 work('buy');act('tab','catalog');check('withdrawn absent from buyer catalog',pg.locator('[data-product-id="'+k+'"]').count()==0);old=ev('cart().lines['+json.dumps(k)+']');forge('add',k);check('withdrawn add rejected',ev('cart().lines['+json.dumps(k)+']')==old);forge('r12-open',k);check('withdrawn selector denied',pg.locator('#r12-dialog').count()==0);check('withdrawn logistics blocked',ev('r8Plans(cart()).length===0'));nav('sell');check('withdrawn absent from seller market',k not in pg.locator('#app').inner_html());ev('location.hash='+json.dumps('#producto/'+k));pg.wait_for_timeout(100);check('withdrawn direct public detail unavailable','Producto no encontrado' in pg.locator('#r11-detail').inner_text());work('rfq');check('withdrawn absent from RFQ existing offers',pg.locator('#r14-offer option[value="'+k+'"]').count()==0)
 work('sell');openedit(k);setedit(k,pub='yes');act('r15-save',k);check('republish same id and resolve availability only',ev(item+'.published&&S.carts.find(c=>c.id==="c1").issues.some(i=>i.kind==="OFFER_WITHDRAWN"&&i.state==="RESOLVED")'));openedit(k);setedit(k,unit='paquete');act('r15-save',k);check('unit change recorded and protected',ev(item+'.unit==="paquete"&&S.carts.find(c=>c.id==="c1").issues.some(i=>i.kind==="UNIT_CHANGED"&&i.state==="OPEN")'));pg.set_viewport_size({'width':375,'height':812});check('mobile seller no overflow',ev('document.documentElement.scrollWidth<=innerWidth'));pg.screenshot(path=str(out/'AMA_R015_SELLER_MOBILE.png'),full_page=True);act('login');old=ev('JSON.stringify('+item+')');forge('r15-save',k);check('logout prevents edit',ev('JSON.stringify('+item+')')==old);pg.context.close()
 pg=load(after,True);work('buy');check('explicit QA fixture mode exposes lab',pg.locator('#r5-lab-product').count()==1);pg.context.close();check('no runtime errors',not errors);check('no external requests',not requests);b.close()
receipt={'source_sha256':hashlib.sha256(after.read_bytes()).hexdigest(),'tests':results,'passed':sum(x['pass'] for x in results),'total':len(results),'runtime_errors':errors,'external_requests':requests,'method':'Chromium offline, exact HTML set_content, mock localStorage; synthetic only; normal default and explicit QA fixture mode'}
(out/'AMA_R015_TESTS.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');(out/'AMA_R015_RED_GREEN.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2)+'\n');(out/'AMA_R014_R015.patch').write_text(''.join(difflib.unified_diff(before.read_text().splitlines(True),after.read_text().splitlines(True),fromfile='R014/index.html',tofile='R015/index.html')));print(receipt['passed'],receipt['total']);sys.exit(0 if receipt['passed']==receipt['total'] else 1)
