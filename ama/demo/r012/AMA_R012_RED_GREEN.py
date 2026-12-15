from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,difflib,sys
root=Path('/mnt/data'); before=Path(sys.argv[1]) if len(sys.argv)>1 else root/'AMA_DEMO_R011.html'; after=Path(sys.argv[2]) if len(sys.argv)>2 else root/'AMA_DEMO_R012.html'; out=Path(sys.argv[3]) if len(sys.argv)>3 else root/'ama_r012';out.mkdir(parents=True,exist_ok=True)
res=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
 for f in [before,after]:
  pg=b.new_context(offline=True).new_page();pg.set_default_timeout(5000);pg.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:()=>null,setItem:()=>{}}})");pg.set_content(f.read_text());pg.locator('[data-view="buy"]').first.click();pg.locator('[data-act="m-work"][data-id="buy"]').first.click();pg.locator('[data-act="tab"][data-id="catalog"]').first.click();pg.locator('#r10-results').wait_for()
  n=pg.locator('[data-act="r12-open"][data-id="p1"]').count(); old=pg.evaluate('S.carts.find(c=>c.id==="c2").lines.p1||0'); active=pg.evaluate('S.active'); stock=pg.evaluate('product("p1").stock')
  if n:
   pg.locator('[data-act="r12-open"][data-id="p1"]').first.click();pg.select_option('#r12-cart','c2');pg.fill('#r12-qty','3');pg.locator('[data-act="r12-confirm"]').first.click()
  now=pg.evaluate('S.carts.find(c=>c.id==="c2").lines.p1||0'); passed=bool(n and now-old==3 and pg.evaluate('S.active')==active and pg.evaluate('product("p1").stock')==stock)
  res.append({'version':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'selector_count':n,'destination_before':old,'destination_after':now,'active_unchanged':pg.evaluate('S.active')==active,'stock_unchanged':pg.evaluate('product("p1").stock')==stock,'acceptance_pass':passed});pg.context.close()
 b.close()
assert not res[0]['acceptance_pass'] and res[1]['acceptance_pass']
(out/'AMA_R012_RED_GREEN.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res,indent=2))
patch=''.join(difflib.unified_diff(before.read_text().splitlines(True),after.read_text().splitlines(True),fromfile='R011/index.html',tofile='R012/index.html'));(out/'AMA_R011_R012.patch').write_text(patch);print('diff bytes',len(patch.encode()),'source delta',len(after.read_bytes())-len(before.read_bytes()))
