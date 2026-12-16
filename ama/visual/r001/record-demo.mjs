import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir,writeFile } from 'node:fs/promises';
import { performance } from 'node:perf_hooks';
const base='http://127.0.0.1:8765/ama/visual/r001/index.html';
await mkdir('visual-video',{recursive:true});
const browser=await chromium.launch({headless:true,slowMo:180});
const viewport={width:1440,height:900};
const context=await browser.newContext({viewport,recordVideo:{dir:'visual-video/raw',size:viewport}});
const page=await context.newPage();
const video=page.video();
const errors=[],network=[];
page.on('pageerror',e=>errors.push(e.message));
page.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith('http://127.0.0.1:8765/'))network.push(r.url())});
const start=performance.now();
const checkpoints=[];
const holdUntil=async(seconds)=>{const elapsed=(performance.now()-start)/1000;assert.ok(elapsed<=seconds+0.5,'Scene exceeded schedule: '+seconds+' / '+elapsed);await new Promise(r=>setTimeout(r,Math.max(0,seconds*1000-(performance.now()-start))));checkpoints.push({target_seconds:seconds,observed_seconds:(performance.now()-start)/1000});};
const module=async id=>{await page.locator('nav [data-to="'+id+'"]').click();return page.frameLocator('iframe[data-module="'+id+'"]')};
try{
  await page.goto(base);
  await page.locator('#home h1').waitFor();
  await holdUntil(8);
  await page.locator('#startTour').click();
  const buyer=await module('buyer');
  await buyer.locator('[data-nav="checkout"]').click();
  await buyer.locator('#delivery').selectOption('PICKUP');
  await buyer.locator('[data-act="quote"]').click();
  await buyer.locator('[data-act="acceptQuote"]').click();
  await buyer.locator('#accept').check();
  await buyer.locator('[data-act="confirm"]').click();
  await buyer.locator('.receipt').waitFor();
  assert.match(await buyer.locator('.receipt').innerText(),/CONFIRMED_SIMULATED/);
  await holdUntil(26);
  
  const seller=await module('seller');
  await seller.locator('[data-view="catalog"]').click();
  await seller.locator('[data-action="new"]').click();
  await seller.locator('[name="name"]').fill('Cuaderno R005 DEMO');
  await seller.locator('[name="sku"]').fill('AMA-R005');
  await seller.locator('[name="price"]').fill('125.50');
  await seller.locator('[name="stock"]').fill('12');
  await seller.locator('[data-testid="save-offer"]').click();
  await seller.locator('#productGrid').getByText('Cuaderno R005 DEMO',{exact:true}).waitFor();
  await holdUntil(41);
  
  const wish=await module('wish');
  await wish.locator('#examples button').first().click();
  await wish.locator('#amount').fill('5000');
  await wish.locator('#review').click();
  assert.match(await wish.locator('#contribution-status').innerText(),/RESERVA LOCAL/);
  await wish.locator('#ama-cancel-reservation').click();
  assert.match(await wish.locator('#contribution-status').innerText(),/cancelada/);
  await wish.locator('#review').click();
  await wish.locator('#pay').click();
  assert.match(await wish.locator('#contribution-status').innerText(),/CONFIRMADO SIMULADO/);
  assert.equal(await wish.locator('#pay').isDisabled(),true);
  await wish.locator('#receipt').click();
  assert.match(await wish.locator('#contribution-status').innerText(),/AMA-VISUAL-1/);
  await holdUntil(58);
  
  const rfq=await module('rfq');
  await rfq.locator('#actor').selectOption('buyer');
  await rfq.locator('[data-view="mine"]').click();
  await rfq.locator('[data-open="demo-material-oficina"]').click();
  await rfq.locator('.comparison table').waitFor();
  assert.equal(await rfq.locator('.comparison th').count(),3);
  await holdUntil(73);
  
  const account=await module('account');
  await account.getByRole('button',{name:'Iniciar sesión DEMO',exact:true}).click();
  await account.locator('[data-act="login"]').click();
  await account.locator('#screen').getByText('Tu actividad reciente').waitFor();
  await holdUntil(85);
  

  assert.deepEqual(network,[]);
  assert.deepEqual(errors,[]);
  await context.close();
  await video.saveAs('visual-video/AMA-demo.webm');
  await writeFile('visual-video/receipt.json',JSON.stringify({mode:'DEMO_LOCAL_ONLY',audio:'NONE',viewport,checkpoints,network,errors},null,2));
  console.log('RECORDING PASS: five simulated scenes, no external requests');
} finally {await browser.close();}
