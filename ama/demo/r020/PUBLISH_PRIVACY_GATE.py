"""Local publication gate acceptance. Synthetic patterns only; no fixture values in receipts."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse, hashlib, json, os, re, sys
from notice_guard import valid_notice
p=argparse.ArgumentParser();p.add_argument('html',type=Path);p.add_argument('output',type=Path);p.add_argument('--expect-baseline',type=Path);a=p.parse_args()
raw=a.html.read_bytes();digest=hashlib.sha256(raw).hexdigest();results=[];errors=[];requests=[]
# Non-routable synthetic examples: zero subscriber digits, invalid domains, invented CURP-like patterns.
BAD=[('email','plain','persona@example.invalid'),('email','uppercase_plus','PERSONA+demo@EXAMPLE.INVALID'),('email','subdomain','demo@sub.example.invalid'),('telephone','compact','5500000000'),('telephone','spaces','55 0000 0000'),('telephone','hyphens','55-0000-0000'),('telephone','parentheses','(55) 0000 0000'),('telephone','country_spaces','+52 55 0000 0000'),('telephone','country_compact','+525500000000'),('telephone','country_parentheses','+52 (55) 0000-0000'),('telephone','three_digit_area','(777) 000-0000'),('curp','uppercase','XXXX000101HNEXXX00'),('curp','lowercase','xxxx000101hnexxx00')]
GOOD=[('quantity','Necesito 3 cuadernos y 12 lápices.'),('price','Presupuesto $1,250.50 MXN.'),('price_integer','Precio 1000 pesos.'),('date_iso','Entrega 2026-12-15.'),('date_slashes','Entrega 15/12/2026.'),('folio','Folio 0001234567.'),('folio_hyphen','Folio ABC-2026-001234.'),('isbn_hyphen','ISBN 978-0-306-40615-7.'),('isbn_compact','ISBN 9780306406157.')]
# Extra shape-only telephone fixtures use deliberately invalid national area codes (00/01/000).
# They are generated strings, never contacted; the gate is a pattern screen, not allocation validation.
EXTRA_BAD=[('telephone','varied_compact','0012345678'),('telephone','varied_spaces','01 2345 6789'),('telephone','varied_hyphens','00-9876-5432'),('telephone','varied_parentheses','(01) 2468 1357'),('telephone','varied_dots','00.1234.5678'),('telephone','varied_pairs_spaces','01 23 45 67 89'),('telephone','varied_pairs_dots','00.12.34.56.78'),('telephone','varied_pairs_hyphens','01-23-45-67-89'),('telephone','varied_country','+52 (00) 1234-5678'),('telephone','varied_three_digit','(000) 123-4567'),('telephone','explicit_phone_label','Teléfono 0012345678')]
EXTRA_GOOD=[('same_digits_labeled_folio','Folio 0012345678.'),('same_digits_labeled_folio_colon','FOLIO: 0012345678.'),('isbn10_compact','ISBN 0306406152.'),('isbn10_hyphen','ISBN 0-306-40615-2.')]
FIELDS={'title':('#rename',r't[ií]tulo|nombre'),'story':('#story',r'historia|descripci[oó]n'),'note_p1':('[data-r6-public-note="p1"]',r'nota'),'note_p2':('[data-r6-public-note="p2"]',r'nota')}
CATEGORIES={'email':r'correo|e-?mail','telephone':r'tel[eé]fono|telef[oó]nic','curp':r'curp'}
def add(name,**checks):
 row={'name':name,'checks':{k:bool(v) for k,v in checks.items()}};row['pass']=all(row['checks'].values());results.append(row);print(name,'PASS' if row['pass'] else 'FAIL',flush=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
 def setup():
  ctx=b.new_context(offline=True);pg=ctx.new_page();pg.set_default_timeout(4000);pg.on('pageerror',lambda e:errors.append('PAGE_ERROR'));pg.on('request',lambda r:requests.append('EXTERNAL_REQUEST'));pg.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem:k=>window.__s?.[k]??null,setItem:(k,v)=>{(window.__s??={})[k]=v}}})");pg.set_content(raw.decode('utf-8'));pg.locator('[data-view="buy"]').click();pg.locator('[data-act="m-work"][data-id="buy"]').click();act(pg,'login');pg.fill('#story','Necesito material para estudiar.');return ctx,pg
 def ev(pg,s):return pg.evaluate(s)
 def act(pg,x):pg.locator('button[data-act="'+x+'"]').first.click()
 def forge(pg):pg.evaluate('()=>{const x=document.createElement("button");x.dataset.act="r6-confirm";x.dataset.id=cart().id;document.body.append(x);x.click();x.remove()}')
 def setfield(pg,field,value):
  pg.fill(FIELDS[field][0],value)
  if field=='title':act(pg,'rename')
 def getfield(pg,field):return pg.locator(FIELDS[field][0]).input_value()
 def state(pg):return ev(pg,'JSON.stringify({public:cart().public,active:cart().activePublication??null,versions:cart().publications||[],lines:cart().lines,paid:cart().paid,stock:S.catalog,orders:S.orders,receipts:S.receipts})')
 def token(pg):return ev(pg,'!!cart().previewToken')
 def preview(pg):return pg.locator('#r6-preview-box').count()>0
 def notice(pg):return pg.locator('#notice').inner_text()
 def safe_publish(pg):act(pg,'publish');act(pg,'r6-confirm')
 def no_public(pg):return not ev(pg,'cart().public') and ev(pg,'(cart().publications||[]).length')==0
 def action_message(pg,field,cat,value):
  return valid_notice(notice(pg),field,cat)
 def reject_case(field,cat,variant,value,sensitive=None):
  ctx,pg=setup();setfield(pg,field,value);before=state(pg);act(pg,'publish');pre=(not preview(pg) and not token(pg));msg=action_message(pg,field,cat,sensitive or value);unchanged=state(pg)==before;draft=getfield(pg,field)==value;forge(pg);add(f'reject/{field}/{cat}/{variant}',no_preview_or_token=pre,actionable_without_echo=msg,unchanged_after_preview=unchanged,private_draft_retained=draft,confirmation_no_public=no_public(pg),unchanged_after_confirm=state(pg)==before,confirm_notice_without_echo=action_message(pg,field,cat,sensitive or value),draft_after_confirm=getfield(pg,field)==value);ctx.close()
 def accept_case(field,variant,value):
  ctx,pg=setup();setfield(pg,field,value);before=ev(pg,'JSON.stringify([S.catalog,S.orders,S.receipts,cart().paid,cart().lines])');act(pg,'publish');pre=preview(pg) and token(pg)
  if pg.locator('[data-act="r6-confirm"]').count():act(pg,'r6-confirm')
  snap=ev(pg,'cart().publications?.at(-1)??null');matches=bool(snap and (snap['title']==value if field=='title' else snap['story']==value if field=='story' else any(x['offerId']==field.split('_')[1] and x['note']==value for x in snap['lines'])));add(f'accept/{field}/{variant}',preview_token=pre,published=ev(pg,'cart().public&&(cart().publications||[]).length===1'),content_preserved=matches,commercial_unchanged=ev(pg,'JSON.stringify([S.catalog,S.orders,S.receipts,cart().paid,cart().lines])')==before);ctx.close()
 for field in ('title','story','note_p1'):
  for cat,variant,value in BAD:reject_case(field,cat,variant,value)
  for variant,value in GOOD:accept_case(field,variant,value)
 for cat,variant,value in [BAD[0],BAD[4],BAD[-2]]:reject_case('note_p2',cat,variant,value)
 # Benign context must not become a global exemption for a second, sensitive pattern.
 for field,cat,variant,prefix,secret in [('story','email','mixed_price','Precio $125.50 MXN. Contacto ',BAD[0][2]),('title','telephone','mixed_date','Entrega 2026-12-15. Tel. ',BAD[4][2]),('note_p1','telephone','mixed_folio','Folio 0001234567. Tel. ',BAD[4][2]),('note_p2','curp','mixed_isbn','ISBN 978-0-306-40615-7. ',BAD[-2][2])]:
  reject_case(field,cat,variant,prefix+secret,secret)
 # Preserve the v3 cases; append varied forms, context minimal pairs and second-note coverage.
 for field in ('title','story','note_p1','note_p2'):
  for cat,variant,value in EXTRA_BAD:reject_case(field,cat,variant,value)
  for variant,value in EXTRA_GOOD:accept_case(field,variant,value)
 # A folio/ISBN label protects only its own token, not a later unlabelled number or telephone.
 for field,variant,prefix,secret in [('title','folio_then_unlabelled','Folio 0012345678. ',EXTRA_BAD[1][2]),('story','isbn_then_pairs','ISBN 0306406152. ',EXTRA_BAD[6][2]),('note_p1','folio_then_tel','Folio 0012345678. Tel. ',EXTRA_BAD[4][2]),('note_p2','price_then_pairs','Precio $125.50. ',EXTRA_BAD[7][2])]:
  reject_case(field,'telephone',variant,prefix+secret,secret)
 # Contract green 1: a previously valid preview must be invalidated even on a forged click.
 ctx,pg=setup();act(pg,'publish');pre=preview(pg) and token(pg);setfield(pg,'story',BAD[0][2]);before=state(pg);forge(pg);add('green/stale-preview-denied',safe_preview_existed=pre,no_publication=no_public(pg),no_token=not token(pg),draft_preserved=getfield(pg,'story')==BAD[0][2],unchanged=state(pg)==before);ctx.close()
 # White-box isolation: a stale-token-only implementation must fail even with a matching token.
 for field,cat,variant,value in [('title',*BAD[0]),('story',*BAD[4]),('note_p2',*BAD[-2])]:
  ctx,pg=setup();act(pg,'publish');pre=preview(pg) and token(pg);setfield(pg,field,value);before=state(pg);ev(pg,'cart().previewToken=r6Token(cart())');matching=ev(pg,'cart().previewToken===r6Token(cart())');forge(pg);add(f'confirm/revalidate/{field}/{cat}',safe_preview_existed=pre,matching_token_precondition=matching,no_publication=no_public(pg),token_invalidated=not token(pg),actionable_without_echo=action_message(pg,field,cat,value),draft_preserved=getfield(pg,field)==value,unchanged=state(pg)==before);ctx.close()
 # Contract green 2: rejection cannot supersede a previously confirmed version.
 ctx,pg=setup();safe_publish(pg);before=state(pg);old=ev(pg,'JSON.stringify(r17Projection(cart()))');setfield(pg,'story',BAD[0][2]);act(pg,'publish');pre=not preview(pg) and not token(pg);forge(pg);add('green/confirmed-snapshot-preserved',prior_publication_existed=old!='null',no_new_preview=pre,public_projection_unchanged=ev(pg,'JSON.stringify(r17Projection(cart()))')==old,unchanged=state(pg)==before,draft_preserved=getfield(pg,'story')==BAD[0][2]);ctx.close()
 # Contract green 3: private notes do not enter public scanning or the projection allowlist.
 ctx,pg=setup();private=' '.join([BAD[0][2],BAD[4][2],BAD[-2][2]]);pg.fill('#r5-notes',private);act(pg,'r5-meta');act(pg,'publish');pre=preview(pg) and token(pg)
 if pg.locator('[data-act="r6-confirm"]').count():act(pg,'r6-confirm')
 pub=ev(pg,'JSON.stringify([cart().publications||[],r17Projection(cart())])');pg.locator('[data-view="buy"]').click();market=pg.locator('#app').inner_text();add('green/private-notes-excluded',preview_token=pre,published=ev(pg,'cart().public'),private_note_retained=ev(pg,'cart().meta.notes')==private,absent_from_public=all(x not in pub and x not in market for x in [BAD[0][2],BAD[4][2],BAD[-2][2]]));ctx.close()
 # Contract green 4: all public fields accepted together.
 ctx,pg=setup();setfield(pg,'title','Material para 3 personas');setfield(pg,'story','Presupuesto $1,250.50 MXN. Entrega 2026-12-15.');setfield(pg,'note_p1','Folio ABC-2026-001234.');setfield(pg,'note_p2','ISBN 978-0-306-40615-7.');act(pg,'publish');pre=preview(pg) and token(pg)
 if pg.locator('[data-act="r6-confirm"]').count():act(pg,'r6-confirm')
 snap=ev(pg,'cart().publications?.at(-1)??null');add('green/all-benign-fields',preview_token=pre,published=ev(pg,'cart().public'),exact_title=bool(snap and snap['title']=='Material para 3 personas'),exact_story=bool(snap and snap['story']=='Presupuesto $1,250.50 MXN. Entrega 2026-12-15.'),exact_notes=bool(snap and {x['offerId']:x['note'] for x in snap['lines']}=={'p1':'Folio ABC-2026-001234.','p2':'ISBN 978-0-306-40615-7.'}));ctx.close()
 # R020: explicit contextual and Unicode cases in every public field.
 extra=json.loads(Path(__file__).with_name('AMA_PUBLISH_ACCEPTANCE_R020.json').read_text())['additional_cases']
 for field in ('title','story','note_p1','note_p2'):
  for t in extra:
   if t['expect']=='reject':reject_case(field,t['category'],'r020_'+t['name'],t['synthetic'])
   else:accept_case(field,'r020_'+t['name'],t['synthetic'])
 b.close()
report={'schema':'AMA_PUBLISH_PRIVACY_GATE/3','source_sha256':digest,'tests':results,'passed':sum(x['pass'] for x in results),'total':len(results),'runtime_errors':errors,'external_requests':requests,'scope':'synthetic patterns; local publication gate; no fixture values in receipt'}
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
if a.expect_baseline:
 expected=json.loads(a.expect_baseline.read_text());ok=report==expected and not errors and not requests and report['passed']<report['total'];print('BASELINE_RED_REPRODUCED' if ok else 'BASELINE_MISMATCH');sys.exit(0 if ok else 1)
print(f"{report['passed']}/{report['total']}");sys.exit(0 if report['passed']==report['total'] and not errors and not requests else 1)
