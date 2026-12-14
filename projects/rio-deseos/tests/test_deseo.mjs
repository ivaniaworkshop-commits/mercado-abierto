// RÍO Deseos · DEV-DES-01 · pruebas offline.
// Ejecutar desde la raíz del módulo:  node --test tests/test_deseo.mjs
// El script se carga en un contexto vm aislado SIN fetch/XMLHttpRequest reales: cualquier
// intento de red queda registrado y falla la prueba.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const ROOT = new URL('../', import.meta.url);
const JS_PATH = new URL('extensions/deseos/assets/deseo.js', ROOT);
const LIQUID_PATH = new URL('extensions/deseos/blocks/deseo.liquid', ROOT);
const CSS_PATH = new URL('extensions/deseos/assets/deseo.css', ROOT);
const TOML_PATH = new URL('extensions/deseos/shopify.extension.toml', ROOT);
const SOURCE = readFileSync(JS_PATH, 'utf8');
const LIQUID = readFileSync(LIQUID_PATH, 'utf8');
const CSS = readFileSync(CSS_PATH, 'utf8');
const TOML = readFileSync(TOML_PATH, 'utf8');
const LIQUID_NO_COMMENTS = LIQUID.replace(/\{%-?\s*comment\s*-?%\}[\s\S]*?\{%-?\s*endcomment\s*-?%\}/g, '');

const LONG_ID = '12345678901234567890123'; // > Number.MAX_SAFE_INTEGER
// Se arma por partes para que ningún sanitizador de transporte (p. ej. el de GitHub) reescriba el literal.
const LT = String.fromCharCode(60);
const XSS_LABEL = LT + 'img src=x onerror="alert(1)">' + LT + 'script>alert(2)' + LT + '/script>';

// ---------- Carga aislada con trampas de red ----------
function loadModule(extraGlobals = {}) {
  const netCalls = [];
  const trap = (name) => function () { netCalls.push(name); throw new Error('RED PROHIBIDA: ' + name); };
  const sandbox = {
    fetch: trap('fetch'),
    XMLHttpRequest: trap('XMLHttpRequest'),
    WebSocket: trap('WebSocket'),
    EventSource: trap('EventSource'),
    navigator: { sendBeacon: trap('sendBeacon') },
    ...extraGlobals
  };
  const context = vm.createContext(sandbox);
  vm.runInContext(SOURCE, context, { filename: 'deseo.js' });
  return { api: context.RioDeseos, netCalls, context };
}

// ---------- DOM falso mínimo (innerHTML prohibido) ----------
class FakeElement {
  constructor(doc, tag) {
    this.ownerDocument = doc;
    this.tagName = tag.toUpperCase();
    this.attrs = new Map();
    this.children = [];
    this.parentNode = null;
    this._text = '';
    this.listeners = {};
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.checked = false;
  }
  setAttribute(k, v) { this.attrs.set(k, String(v)); }
  getAttribute(k) { return this.attrs.has(k) ? this.attrs.get(k) : null; }
  hasAttribute(k) { return this.attrs.has(k); }
  removeAttribute(k) { this.attrs.delete(k); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  removeChild(c) { this.children = this.children.filter((x) => x !== c); c.parentNode = null; return c; }
  get firstChild() { return this.children[0] || null; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(''); }
  set textContent(v) { this.children = []; this._text = String(v); }
  get innerHTML() { throw new Error('innerHTML prohibido'); }
  set innerHTML(v) { this.ownerDocument.htmlSinks.push(v); throw new Error('innerHTML prohibido'); }
  set outerHTML(v) { this.ownerDocument.htmlSinks.push(v); throw new Error('outerHTML prohibido'); }
  insertAdjacentHTML(p, v) { this.ownerDocument.htmlSinks.push(v); throw new Error('insertAdjacentHTML prohibido'); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  dispatch(type) {
    const ev = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } };
    (this.listeners[type] || []).forEach((f) => f(ev));
    return ev;
  }
  focus() { this.ownerDocument.activeElement = this; }
  matches(sel) {
    const m = /^([a-z]+)?(?:\[([a-z-]+)(?:="([^"]*)")?\])?$/i.exec(sel);
    if (!m) throw new Error('selector no soportado: ' + sel);
    if (m[1] && this.tagName !== m[1].toUpperCase()) return false;
    if (m[2]) {
      if (!this.attrs.has(m[2])) return false;
      if (m[3] !== undefined && this.attrs.get(m[2]) !== m[3]) return false;
    }
    return true;
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => n.children.forEach((c) => { if (c.matches(sel)) out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

class FakeDocument {
  constructor() {
    this.htmlSinks = [];
    this.listeners = {};
    this.readyState = 'complete';
    this.activeElement = null;
    this.body = new FakeElement(this, 'body');
  }
  createElement(tag) { return new FakeElement(this, tag); }
  querySelectorAll(sel) { return this.body.querySelectorAll(sel); }
  querySelector(sel) { return this.body.querySelector(sel); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
}

class MemoryStorage {
  constructor(initial = {}) { this.map = new Map(Object.entries(initial)); }
  getItem(k) { return this.map.has(k) ? this.map.get(k) : null; }
  setItem(k, v) { this.map.set(k, String(v)); }
  removeItem(k) { this.map.delete(k); }
}

// Reproduce la estructura que emite deseo.liquid para un producto con 3 variantes.
function buildBlock(doc, { currency = 'MXN', fixtureDemo = true, variants } = {}) {
  const mk = (tag, attrs = {}) => {
    const e = doc.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
    return e;
  };
  const root = mk('div', {
    class: 'rio-deseo', 'data-rio-deseo': '', 'data-block-id': 'b1', 'data-product-id': '987654321',
    'data-currency': currency, 'data-fixture-demo': String(fixtureDemo)
  });
  const form = mk('form', { 'data-rio-deseo-form': '' });
  const select = mk('select', { 'data-rio-deseo-variant': '' });
  (variants || [
    { id: '111', label: XSS_LABEL, price: '129900', available: 'true', image: '//cdn.shopify.com/s/files/a.jpg?width=160' },
    { id: '222', label: 'Taza — Roja', price: '25000', available: 'false', image: '' },
    { id: LONG_ID, label: 'Cobija — Grande', price: '45050', available: 'true', image: 'javascript:alert(1)' }
  ]).forEach((v) => {
    const o = mk('option', { value: v.id, 'data-label': v.label, 'data-price-minor': v.price, 'data-available': v.available, 'data-image': v.image });
    o.textContent = v.label;
    select.appendChild(o);
  });
  select.value = '111';
  const qty = mk('input', { 'data-rio-deseo-qty': '' });
  qty.value = '1';
  const add = mk('button', { type: 'submit', 'data-rio-deseo-add': '' });
  form.appendChild(select); form.appendChild(qty); form.appendChild(add);
  root.appendChild(form);
  root.appendChild(mk('p', { role: 'status', 'data-rio-deseo-status': '' }));
  root.appendChild(mk('p', { 'data-rio-deseo-count': '' }));
  root.appendChild(mk('ul', { 'data-rio-deseo-list': '' }));
  root.appendChild(mk('p', { 'data-rio-deseo-total': '' }));
  const fixture = mk('fieldset', { 'data-rio-deseo-fixture': '' });
  fixture.appendChild(mk('input', { type: 'checkbox', 'data-rio-deseo-consent': '' }));
  fixture.appendChild(mk('button', { type: 'button', 'data-rio-deseo-submit': '' }));
  fixture.appendChild(mk('div', { 'data-rio-deseo-summary': '' }));
  root.appendChild(fixture);
  doc.body.appendChild(root);
  return { root, form, select, qty, add, fixture };
}

// Los objetos creados dentro del contexto vm tienen otro realm: se comparan como datos planos.
const plain = (x) => JSON.parse(JSON.stringify(x));

const item = (over = {}) => ({
  variantId: '111', productId: '987654321', label: 'Mochila — Azul', imageUrl: 'https://cdn.shopify.com/m.jpg',
  unitPriceMinor: 129900, currency: 'MXN', available: true, ...over
});

// ======================= CASOS DEL ENCARGO =======================

test('01 alta: añade una variante con cantidad y precio orientativo', () => {
  const { api } = loadModule();
  const r = api.addItem(api.emptyDraft(), item(), '2');
  assert.equal(r.ok, true);
  assert.equal(r.draft.lines.length, 1);
  assert.deepEqual(plain(r.draft.lines[0]), {
    variantId: '111', productId: '987654321', label: 'Mochila — Azul',
    imageUrl: 'https://cdn.shopify.com/m.jpg', unitPriceMinor: 129900, quantity: 2
  });
  assert.equal(r.draft.revision, 1);
  const est = api.estimate(r.draft);
  assert.equal(est.totalMinor, 259800);
  assert.equal(est.provisional, true);
  assert.equal(api.formatMinor(est.totalMinor), '$2,598.00 MXN');
});

test('02 dedup: misma variante (numérica o GID) se fusiona sumando cantidad', () => {
  const { api } = loadModule();
  let d = api.addItem(api.emptyDraft(), item(), 1).draft;
  const r = api.addItem(d, item({ variantId: 'gid://shopify/ProductVariant/111' }), 3);
  assert.equal(r.ok, true);
  assert.equal(r.merged, true);
  assert.equal(r.draft.lines.length, 1);
  assert.equal(r.draft.lines[0].quantity, 4);
  const over = api.addItem(r.draft, item(), 96); // 4 + 96 = 100 > 99
  assert.equal(over.ok, false);
  assert.equal(over.error, 'QTY_MAX');
});

test('03 cantidad inválida: rechaza 0, negativos, decimales, texto, notación exponencial y >99', () => {
  const { api } = loadModule();
  for (const bad of [0, -1, 1.5, NaN, Infinity, 100, '0', '-1', '1.5', 'abc', '', ' ', '1e3', '0x10', '100', null, undefined, {}, [2]]) {
    const r = api.addItem(api.emptyDraft(), item(), bad);
    assert.equal(r.ok, false, 'debió rechazar ' + String(bad));
    assert.equal(r.error, 'QTY_INVALID');
  }
  assert.equal(api.addItem(api.emptyDraft(), item(), ' 7 ').ok, true);
  assert.equal(api.addItem(api.emptyDraft(), item(), 99).ok, true);
});

test('04 límite de 5 renglones de mercancía', () => {
  const { api } = loadModule();
  let d = api.emptyDraft();
  for (let i = 1; i <= 5; i += 1) {
    const r = api.addItem(d, item({ variantId: String(1000 + i) }), 1);
    assert.equal(r.ok, true);
    d = r.draft;
  }
  const sixth = api.addItem(d, item({ variantId: '2000' }), 1);
  assert.equal(sixth.ok, false);
  assert.equal(sixth.error, 'LIMIT_REACHED');
  // fusionar una existente sí está permitido aunque haya 5
  assert.equal(api.addItem(d, item({ variantId: '1003' }), 1).ok, true);
});

test('05 variante agotada o ausente: no se añade, se marca y bloquea el envío', () => {
  const { api } = loadModule();
  const sold = api.addItem(api.emptyDraft(), item({ available: false }), 1);
  assert.equal(sold.error, 'VARIANT_SOLD_OUT');
  assert.equal(api.addItem(api.emptyDraft(), item({ available: 'false' }), 1).error, 'VARIANT_SOLD_OUT');

  let d = api.addItem(api.emptyDraft(), item({ variantId: '111' }), 1).draft;
  d = api.addItem(d, item({ variantId: '333' }), 1).draft;
  d = api.addItem(d, item({ variantId: '444', productId: '555' }), 1).draft;
  const st = api.availability(d, { productId: '987654321', variants: [{ variantId: '111', available: 'false' }] });
  assert.equal(st['111'], 'SOLD_OUT');
  assert.equal(st['333'], 'MISSING');     // mismo producto, la variante ya no existe
  assert.equal(st['444'], 'UNVERIFIED');  // otro producto: no se puede verificar aquí
  const b = api.buildSubmission(d, { consentVersion: 'v1', statuses: st });
  assert.equal(b.ok, false);
  assert.equal(b.error, 'SUBMIT_BLOCKED_AVAILABILITY');
});

test('06 moneda distinta de MXN: se rechaza', () => {
  const { api } = loadModule();
  for (const cur of ['USD', 'mxn ', 'EUR', '', undefined]) {
    const r = api.addItem(api.emptyDraft(), item({ currency: cur }), 1);
    if (cur === 'mxn ') { assert.equal(r.ok, true); continue; } // normaliza mayúsculas/espacios
    assert.equal(r.ok, false);
    assert.equal(r.error, 'CURRENCY_UNSUPPORTED');
  }
  const stored = JSON.stringify({ schema: api.SCHEMA, currency: 'USD', revision: 1, lines: [] });
  const p = api.parseDraft(stored);
  assert.equal(p.recovered, true);
  assert.equal(p.draft.currency, 'MXN');
});

test('07 identificador largo intacto: nunca pasa por Number', () => {
  const { api } = loadModule();
  assert.ok(BigInt(LONG_ID) > BigInt(Number.MAX_SAFE_INTEGER));
  const r = api.addItem(api.emptyDraft(), item({ variantId: 'gid://shopify/ProductVariant/' + LONG_ID }), 1);
  assert.equal(r.ok, true);
  assert.equal(r.draft.lines[0].variantId, LONG_ID);
  const round = api.parseDraft(api.serializeDraft(r.draft));
  assert.equal(round.draft.lines[0].variantId, LONG_ID);
  const b = api.buildSubmission(round.draft, { consentVersion: 'v1', statuses: {} });
  assert.equal(b.payload.lines[0].variantId, 'gid://shopify/ProductVariant/' + LONG_ID);
  assert.ok(JSON.stringify(b.payload).includes(LONG_ID));
  // Un Number como ID se rechaza (ya habría perdido precisión)
  assert.equal(api.addItem(api.emptyDraft(), item({ variantId: 12345 }), 1).error, 'ID_NOT_STRING');
  for (const bad of ['0', '01', '12a', 'gid://shopify/Product/1', ' 111', '1'.repeat(41)]) {
    assert.equal(api.addItem(api.emptyDraft(), item({ variantId: bad }), 1).error, 'ID_INVALID', bad);
  }
});

test('08 edición y remoción', () => {
  const { api } = loadModule();
  let d = api.addItem(api.emptyDraft(), item(), 1).draft;
  d = api.addItem(d, item({ variantId: '222' }), 1).draft;
  const e = api.setQuantity(d, '111', '5');
  assert.equal(e.ok, true);
  assert.equal(e.draft.lines[0].quantity, 5);
  assert.equal(api.setQuantity(d, '111', '0').error, 'QTY_INVALID');
  assert.equal(api.setQuantity(d, '999', '2').error, 'NOT_FOUND');
  const rm = api.removeLine(e.draft, 'gid://shopify/ProductVariant/111');
  assert.equal(rm.ok, true);
  assert.deepEqual(plain(rm.draft.lines.map((l) => l.variantId)), ['222']);
  assert.equal(api.removeLine(rm.draft, '111').error, 'NOT_FOUND');
  assert.equal(d.lines.length, 2, 'las operaciones no mutan el borrador original');
});

test('09 JSON dañado: se recupera sin lanzar y descarta renglones inválidos', () => {
  const { api } = loadModule();
  for (const raw of ['{', 'null', '[]', '"x"', '{"schema":"otro"}', '{"schema":"rio.deseos.draft.v1","currency":"MXN","lines":"no"}']) {
    const p = api.parseDraft(raw);
    assert.equal(p.recovered, true, raw);
    assert.equal(p.draft.lines.length, 0);
  }
  const mixed = JSON.stringify({
    schema: api.SCHEMA, currency: 'MXN', revision: 4,
    lines: [
      { variantId: '1', label: 'ok', quantity: 2, unitPriceMinor: 100 },
      { variantId: 1, label: 'id numérico', quantity: 1 },
      { variantId: '2', label: '', quantity: 1 },
      { variantId: '3', label: 'qty mala', quantity: 0 },
      { variantId: '1', label: 'duplicado', quantity: 1 },
      null,
      { variantId: '4', label: 'b', quantity: 1 }, { variantId: '5', label: 'c', quantity: 1 },
      { variantId: '6', label: 'd', quantity: 1 }, { variantId: '7', label: 'e', quantity: 1 },
      { variantId: '8', label: 'sexto válido', quantity: 1 }
    ]
  });
  const p = api.parseDraft(mixed);
  assert.equal(p.recovered, true);
  assert.deepEqual(plain(p.draft.lines.map((l) => l.variantId)), ['1', '4', '5', '6', '7']);
  assert.equal(p.draft.revision, 4);
  assert.deepEqual(plain(api.parseDraft(null)), plain({ draft: api.emptyDraft(), recovered: false }));
  // storage que lanza (modo privado, cuota)
  const broken = { getItem() { throw new Error('denegado'); }, setItem() { throw new Error('lleno'); } };
  assert.equal(api.loadDraft(broken).draft.lines.length, 0);
  assert.equal(api.saveDraft(broken, api.emptyDraft()).error, 'STORAGE_UNAVAILABLE');
});

test('10 texto no interpretado como HTML (UI con DOM falso que prohíbe innerHTML)', () => {
  const doc = new FakeDocument();
  const { api } = loadModule();
  const { form, qty } = buildBlock(doc);
  const ui = api.mount(doc.querySelector('[data-rio-deseo]'), { document: doc, storage: new MemoryStorage() });
  qty.value = '2';
  form.dispatch('submit');
  assert.equal(doc.htmlSinks.length, 0);
  const name = doc.querySelector('[data-rio-deseo-list]').querySelector('p');
  assert.equal(name.textContent, XSS_LABEL); // literal, como texto
  assert.equal(name.children.length, 0);     // no se crearon nodos a partir del texto
  assert.equal(doc.querySelectorAll('script').length, 0);
  assert.match(doc.querySelector('[data-rio-deseo-status]').textContent, /^Añadimos /);
  assert.equal(ui.getDraft().lines[0].quantity, 2);
  // Ningún sumidero HTML en el código fuente
  for (const sink of ['innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval(', 'new Function']) {
    assert.equal(SOURCE.includes(sink), false, 'fuente contiene ' + sink);
  }
  // Imagen con esquema peligroso descartada
  assert.equal(api.normalizeItem(item({ imageUrl: 'javascript:alert(1)' })).value.imageUrl, null);
  assert.equal(api.normalizeItem(item({ imageUrl: 'http://x/a.jpg' })).value.imageUrl, null);
  assert.equal(api.normalizeItem(item({ imageUrl: '//cdn.shopify.com/a.jpg' })).value.imageUrl, '//cdn.shopify.com/a.jpg');
  // Caracteres de control (0–31 y 127) se sustituyen por espacios en las etiquetas
  const ctl = 'a' + String.fromCharCode(0) + 'b' + String.fromCharCode(31) + 'c' + String.fromCharCode(127) + 'd';
  assert.equal(api.normalizeItem(item({ label: ctl })).value.label, 'a b c d');
});

test('11 ausencia de llamadas live: flujo completo sin red y adaptador LIVE cerrado', () => {
  const doc = new FakeDocument();
  const { api, netCalls } = loadModule();
  const { form, select, qty, fixture } = buildBlock(doc);
  const storage = new MemoryStorage();
  api.mount(doc.querySelector('[data-rio-deseo]'), { document: doc, storage, now: () => new Date('2026-12-14T21:00:00Z') });
  form.dispatch('submit');
  select.value = LONG_ID; qty.value = '1'; form.dispatch('submit');
  const consent = fixture.querySelector('[data-rio-deseo-consent]');
  const submit = fixture.querySelector('[data-rio-deseo-submit]');
  submit.dispatch('click');
  assert.match(doc.querySelector('[data-rio-deseo-status]').textContent, /consentimiento/);
  consent.checked = true;
  submit.dispatch('click');
  assert.match(fixture.querySelector('[data-rio-deseo-summary]').textContent, /SIMULADO/);
  assert.match(doc.querySelector('[data-rio-deseo-status]').textContent, /no se envió nada/);
  assert.deepEqual(netCalls, []);
  const live = api.createLiveAdapter();
  assert.equal(live.enabled, false);
  assert.equal(live.submit({ lines: [] }).error, 'LIVE_DISABLED');
  assert.deepEqual(netCalls, []);
  for (const net of ['fetch(', 'XMLHttpRequest', 'sendBeacon', 'WebSocket', 'EventSource', 'import(', 'http://', '.src =']) {
    assert.equal(SOURCE.includes(net), false, 'fuente contiene ' + net);
  }
});

// ======================= CONTRATO Y PRIVACIDAD =======================

test('12 la carga de envío no lleva importes del navegador ni referencia', () => {
  const { api } = loadModule();
  const d = api.addItem(api.emptyDraft(), item(), 2).draft;
  assert.equal(api.buildSubmission(d, {}).error, 'CONSENT_REQUIRED');
  assert.equal(api.buildSubmission(api.emptyDraft(), { consentVersion: 'v1' }).error, 'EMPTY');
  const b = api.buildSubmission(d, { consentVersion: 'consent-2026-12', statuses: {} });
  assert.equal(b.ok, true);
  assert.deepEqual(JSON.parse(JSON.stringify(b.payload)), {
    revision: 1, consentVersion: 'consent-2026-12', currency: 'MXN',
    lines: [{ variantId: 'gid://shopify/ProductVariant/111', quantity: 2 }]
  });
  const flat = JSON.stringify(b.payload);
  for (const k of ['Minor', 'price', 'amount', 'total', 'reference', 'label']) assert.equal(flat.includes(k), false, k);
});

test('13 summary del servidor: lista blanca, descarta dirección, GID de pedido y aportantes', () => {
  const { api } = loadModule();
  const r = api.sanitizeSummary({
    state: 'EN_REVISION', asOf: '2026-12-14T21:00:00Z', provisional: true, targetMinor: 50000, appliedMinor: 10000,
    lines: [{ label: 'Mochila', targetMinor: 50000, appliedMinor: 10000, contributor: 'Ana' }],
    shippingAddress: 'Calle 1', orderGid: 'gid://shopify/Order/1', contributors: [{ name: 'Ana' }], token: 'x'
  });
  assert.equal(r.ok, true);
  assert.deepEqual(Object.keys(r.summary).sort(), ['appliedMinor', 'asOf', 'lines', 'provisional', 'state', 'targetMinor']);
  assert.deepEqual(Object.keys(r.summary.lines[0]).sort(), ['appliedMinor', 'label', 'targetMinor']);
  for (const bad of [
    null, {}, { state: 'ok' },
    { state: 'A', asOf: 'nunca', provisional: true, targetMinor: 1, appliedMinor: 0, lines: [] },
    { state: 'A', asOf: '2026-12-14', provisional: 'si', targetMinor: 1, appliedMinor: 0, lines: [] },
    { state: 'A', asOf: '2026-12-14', provisional: true, targetMinor: 1, appliedMinor: 2, lines: [] },
    { state: 'A', asOf: '2026-12-14', provisional: true, targetMinor: 1.5, appliedMinor: 0, lines: [] },
    { state: 'A', asOf: '2026-12-14', provisional: true, targetMinor: 1, appliedMinor: 0, lines: [{ label: '', targetMinor: 1, appliedMinor: 0 }] }
  ]) assert.equal(api.sanitizeSummary(bad).ok, false, JSON.stringify(bad));
});

test('14 persistencia: solo campos permitidos, sin datos personales ni credenciales', () => {
  const doc = new FakeDocument();
  const { api } = loadModule();
  const { form } = buildBlock(doc);
  const storage = new MemoryStorage();
  api.mount(doc.querySelector('[data-rio-deseo]'), { document: doc, storage });
  form.dispatch('submit');
  const keys = [...storage.map.keys()];
  assert.deepEqual(keys, [api.STORAGE_KEY]);
  const saved = JSON.parse(storage.getItem(api.STORAGE_KEY));
  assert.deepEqual(Object.keys(saved).sort(), ['currency', 'lines', 'revision', 'schema']);
  assert.deepEqual(Object.keys(saved.lines[0]).sort(), ['imageUrl', 'label', 'productId', 'quantity', 'unitPriceMinor', 'variantId']);
  assert.doesNotMatch(storage.getItem(api.STORAGE_KEY), /token|secret|password|email|address|phone|customer/i);
  // recarga: otro montaje lee el mismo borrador
  const doc2 = new FakeDocument();
  buildBlock(doc2);
  const ui2 = api.mount(doc2.querySelector('[data-rio-deseo]'), { document: doc2, storage });
  assert.equal(ui2.getDraft().lines.length, 1);
});

test('15 UI: edición, remoción, agotado, moneda y simulación con precio de servidor', () => {
  const doc = new FakeDocument();
  const { api } = loadModule();
  const { form, select, qty, fixture } = buildBlock(doc);
  const ui = api.mount(doc.querySelector('[data-rio-deseo]'), { document: doc, storage: new MemoryStorage(), now: () => new Date('2026-12-14T21:00:00Z') });
  const status = doc.querySelector('[data-rio-deseo-status]');
  select.value = '222'; form.dispatch('submit');
  assert.equal(status.textContent, api.MESSAGES.VARIANT_SOLD_OUT);
  select.value = '111'; qty.value = '1.5'; form.dispatch('submit');
  assert.equal(status.textContent, api.MESSAGES.QTY_INVALID);
  qty.value = '3'; form.dispatch('submit');
  const input = doc.querySelector('[data-rio-deseo-list]').querySelector('input');
  input.value = '0'; input.dispatch('change');
  assert.equal(input.value, '3'); // revierte valor inválido
  input.value = '4'; input.dispatch('change');
  assert.equal(ui.getDraft().lines[0].quantity, 4);
  assert.match(doc.querySelector('[data-rio-deseo-total]').textContent, /\$5,196\.00 MXN.*No es una cotización/);
  fixture.querySelector('[data-rio-deseo-consent]').checked = true;
  fixture.querySelector('[data-rio-deseo-submit]').dispatch('click');
  assert.match(fixture.querySelector('[data-rio-deseo-summary]').textContent, /Meta: \$5,196\.00 MXN/);
  const rm = doc.querySelector('[data-rio-deseo-list]').querySelector('button');
  assert.match(rm.getAttribute('aria-label'), /^Quitar .* de la lista$/);
  rm.dispatch('click');
  assert.equal(ui.getDraft().lines.length, 0);
  assert.equal(doc.activeElement, doc.querySelector('[data-rio-deseo-add]'));
  assert.equal(fixture.querySelector('[data-rio-deseo-submit]').disabled, true);

  // Tienda en USD: no se añade nada
  const docUsd = new FakeDocument();
  const b = buildBlock(docUsd, { currency: 'USD' });
  const uiUsd = api.mount(docUsd.querySelector('[data-rio-deseo]'), { document: docUsd, storage: new MemoryStorage() });
  b.form.dispatch('submit');
  assert.equal(uiUsd.getDraft().lines.length, 0);
  assert.equal(docUsd.querySelector('[data-rio-deseo-status]').textContent, api.MESSAGES.CURRENCY_UNSUPPORTED);

  // Simulación apagada: fieldset oculto y el clic no hace nada
  const docOff = new FakeDocument();
  const off = buildBlock(docOff, { fixtureDemo: false });
  api.mount(docOff.querySelector('[data-rio-deseo]'), { document: docOff, storage: new MemoryStorage() });
  assert.equal(off.fixture.hidden, true);
});

test('16 autoInit: monta una vez, tolera doble carga del script y no rompe sin document', () => {
  const doc = new FakeDocument();
  buildBlock(doc);
  const storage = new MemoryStorage();
  const { api, context } = loadModule({ document: doc, localStorage: storage });
  assert.equal(doc.querySelector('[data-rio-deseo]').getAttribute('data-rio-deseo-ready'), 'true');
  vm.runInContext(SOURCE, context); // segunda inclusión del bloque en la misma página
  assert.equal(context.RioDeseos, api);
  assert.equal(api.autoInit(context), 0);
  assert.equal(loadModule().api.autoInit({}), 0);
  const throwingStorage = { get localStorage() { throw new Error('SecurityError'); }, document: new FakeDocument() };
  buildBlock(throwingStorage.document);
  assert.equal(api.autoInit(throwingStorage), 1);
});

test('17 capacidad de aportes apagada (ruta C) y sin promesas de cobro/crédito en textos visibles', () => {
  const { api } = loadModule();
  assert.equal(api.CONTRIBUTIONS_ENABLED, false);
  // Textos visibles: literales de cadena del JS + Liquid sin el bloque {% comment %}.
  const jsStrings = (SOURCE.match(/'(?:[^'\\\n]|\\.)*'/g) || []).join(' ');
  const visible = (jsStrings + ' ' + LIQUID_NO_COMMENTS).toLowerCase();
  for (const word of ['aportar', 'aporta ', 'pagar', 'checkout', 'crédito', 'qr', 'clabe', 'spei', 'codi', 'tarjeta']) {
    assert.equal(visible.includes(word), false, 'aparece: ' + word);
  }
});

// ======================= LIQUID / CSS / TOML (estático) =======================

test('18 Liquid: toda salida de texto escapada; números y tags de asset en lista cerrada', () => {
  const allowedRaw = new Set([
    'block.id', 'rio_product.id', 'variant.id', 'variant.price', 'variant.available',
    'block.settings.fixture_demo', 'block.shopify_attributes',
    "'deseo.css' | asset_url | stylesheet_tag", "'deseo.js' | asset_url"
  ]);
  const outputs = [...LIQUID.matchAll(/\{\{-?\s*([\s\S]*?)\s*-?\}\}/g)].map((m) => m[1].trim());
  assert.ok(outputs.length > 10);
  const unsafe = outputs.filter((o) => !/\|\s*escape\s*$/.test(o) && !allowedRaw.has(o));
  assert.deepEqual(unsafe, []);
});

test('19 Liquid: schema JSON válido de app block y sin carrito/checkout nativos', () => {
  const m = /\{%\s*schema\s*%\}([\s\S]*?)\{%\s*endschema\s*%\}/.exec(LIQUID);
  assert.ok(m, 'falta schema');
  const schema = JSON.parse(m[1]);
  assert.equal(schema.target, 'section');
  assert.ok(schema.name.length <= 25);
  const ids = schema.settings.map((s) => s.id);
  assert.deepEqual(ids, ['heading', 'add_label', 'product', 'fixture_demo']);
  assert.equal(schema.settings.find((s) => s.id === 'fixture_demo').default, false);
  for (const banned of ['/cart', 'routes.cart', "form 'product'", 'form "product"', 'checkout', 'payment_button', 'action=']) {
    assert.equal(LIQUID_NO_COMMENTS.includes(banned), false, 'Liquid contiene ' + banned);
  }
  // etiquetas Liquid balanceadas
  const count = (re) => (LIQUID.match(re) || []).length;
  // dentro de {%- liquid %} las etiquetas van sin llaves, una por línea
  assert.equal(count(/\{%-?\s*if\s/g) + count(/^\s*if\s/gm), count(/\{%-?\s*endif\s*-?%\}/g) + count(/^\s*endif\s*$/gm));
  assert.equal(count(/\{%-?\s*for\s/g), count(/\{%-?\s*endfor\s*-?%\}/g));
  assert.equal(count(/\{%-?\s*unless\s/g), count(/\{%-?\s*endunless\s*-?%\}/g));
});

test('20 accesibilidad y móvil (estático)', () => {
  for (const id of ['rio-deseo-variant-', 'rio-deseo-qty-']) {
    assert.ok(LIQUID.includes(`for="${id}{{ block.id }}"`), 'label para ' + id);
    assert.ok(LIQUID.includes(`id="${id}{{ block.id }}"`), 'id para ' + id);
  }
  assert.match(LIQUID, /role="status" aria-live="polite"/);
  assert.match(LIQUID, /inputmode="numeric"/);
  assert.match(LIQUID, /<legend/);
  for (const b of LIQUID.match(/<button[^>]*>/g)) assert.match(b, /type="(submit|button)"/);
  assert.match(CSS, /min-height:\s*44px/);
  assert.match(CSS, /:focus-visible/);
  assert.match(CSS, /prefers-reduced-motion/);
  assert.match(CSS, /forced-colors/);
  assert.match(SOURCE, /setAttribute\('aria-label', 'Quitar '/);
});

test('21 shopify.extension.toml con el formato documentado (name + type = "theme")', () => {
  const lines = TOML.split('\n').filter((l) => l.trim() && !l.trim().startsWith('#'));
  assert.deepEqual(lines, ['name = "rio-deseos"', 'type = "theme"']);
});
