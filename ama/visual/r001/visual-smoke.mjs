import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
const base='http://127.0.0.1:8765/ama/visual/r001/index.html';
await mkdir('visual-evidence',{recursive:true});
const browser=await chromium.launch({headless:true});
try {
 for(const viewport of [{width:1440,height:900},{width:390,height:844}]){
  const page=await browser.newPage({viewport});
  const errors=[],network=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith('http://127.0.0.1:8765/'))network.push(r.url())});
  await page.goto(base);
  await page.locator('#home h1').waitFor();
  await page.screenshot({path:'visual-evidence/home-'+viewport.width+'.png',fullPage:true});
  for(const id of ['buyer','seller','wish','rfq','account']){
   await page.locator('nav [data-to="'+id+'"]').click();
   const iframe=page.locator('iframe[data-module="'+id+'"]');
   await iframe.waitFor({state:'visible'});
   const frame=page.frameLocator('iframe[data-module="'+id+'"]');
   await frame.locator('body').waitFor({state:'visible'});
   const body=await frame.locator('body').innerText();
   assert.ok(body.trim().length>120,id+' empty view');
   assert.equal(await frame.locator('html').evaluate(e=>getComputedStyle(e).getPropertyValue('--green').trim()),'#087f68',id+' shared theme');
   assert.equal(await frame.locator('#ama-shared-theme').count(),1);
   assert.equal(await page.locator('#current').innerText(),{buyer:'Comprar',seller:'Vender',wish:'Deseos',rfq:'Cotizar',account:'Mi cuenta'}[id]);
   await page.screenshot({path:'visual-evidence/'+id+'-'+viewport.width+'.png',fullPage:true});
  }
  await page.locator('#prev').click();
  assert.equal(await page.locator('#current').innerText(),'Cotizar');
  await page.locator('#next').click();
  assert.equal(await page.locator('#current').innerText(),'Mi cuenta');
  await page.locator('#present').click();
  assert.equal(await page.locator('#present').getAttribute('aria-pressed'),'true');
  await page.locator('nav [data-to="home"]').click();
  assert.equal(await page.locator('#home').isVisible(),true);
  await page.locator('#startTour').click();
  assert.equal(await page.locator('#current').innerText(),'Comprar');
  assert.equal(await page.locator('#sceneTime').innerText(),'00:08–00:26 · guía');
  assert.equal(await page.locator('#narrative').isVisible(),true);
  await page.screenshot({path:'visual-evidence/presentation-'+viewport.width+'.png',fullPage:true});
  for(const [id,interval] of [['seller','00:26–00:41'],['wish','00:41–00:58'],['rfq','00:58–01:13'],['account','01:13–01:25']]){
   await page.locator('#next').click();
   assert.equal(await page.locator('#sceneTime').innerText(),interval+' · guía');
   assert.equal(await page.locator('iframe[data-module="'+id+'"]').isVisible(),true);
  }
  assert.equal(await page.locator('#next').isDisabled(),true);
  await page.locator('#present').click();
  assert.equal(await page.locator('#narrative').isVisible(),false);
  assert.ok(await page.locator('html').evaluate(e=>e.scrollWidth<=innerWidth+1),'shell horizontal overflow');
  assert.deepEqual(network,[]);
  assert.deepEqual(errors,[]);
  await page.close();
  console.log('VISUAL PASS viewport '+viewport.width+' · five module loads, shared theme, guided presentation and zero external requests');
 }
} finally {await browser.close()}
