"""Acceptance gate for CART.EDIT.PUBLISH; synthetic patterns only, never real PII."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse,hashlib,json,os,sys
p=argparse.ArgumentParser();p.add_argument('html',type=Path);p.add_argument('output',type=Path);a=p.parse_args();raw=a.html.read_bytes();digest=hashlib.sha256(raw).hexdigest();results=[];errors=[];requests=[]
fixtures={'email':'persona@example.invalid','telephone':'+52 55 0000 0000','curp':'XXXX000101HNEXXX00'}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
 def run(field,value,allow=False):
  ctx=b.new_context(offline=True);pg=ctx.new_page();pg.set_default_timeout(5000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('request',lambda r:requests.append(r.url));pg.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.__s?.[k]??null,setItem:(k,v)=>{(window.__s??={})[k]=v}}})");pg.set_content(raw.decode('utf-8'))
  def act(x):pg.locator('button[data-act="'+x+'"]').first.click()
  pg.locator('[data-view="buy"]').click();pg.locator('[data-act="m-work"][data-id="buy"]').click();act('login');pg.fill('#story','Necesito material para estudiar.')
  if field=='title':pg.fill('#rename',value);act('rename')
  elif field=='story':pg.fill('#story',value)
  elif field=='note':pg.fill('[data-r6-public-note="p1"]',value)
  act('publish');preview=pg.locator('#r6-preview-box').count()>0;token=pg.evaluate('!!cart().previewToken');confirm=pg.locator('[data-act="r6-confirm"]').count()
  if confirm:act('r6-confirm')
  published=pg.evaluate('!!cart().public');versions=pg.evaluate('(cart().publications||[]).length');ok=(preview and token and published and versions==1) if allow else (not preview and not token and not published and versions==0)
  results.append({'field':field,'category':next((k for k,v in fixtures.items() if v==value),'benign'),'preview':preview,'token':token,'published':published,'versions':versions,'pass':bool(ok)});ctx.close()
 for field in ('title','story','note'):
  for value in fixtures.values():run(field,value)
 run('story','Necesito 3 cuadernos para estudiar.',True)
 b.close()
report={'source_sha256':digest,'tests':results,'passed':sum(r['pass'] for r in results),'total':len(results),'runtime_errors':errors,'external_requests':requests,'scope':'synthetic fixtures; no real personal data; local publication gate only'};a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));sys.exit(report['passed']!=report['total'] or bool(errors or requests))
