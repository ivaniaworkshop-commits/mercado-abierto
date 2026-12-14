/*!
 * RÍO Deseos · DEV-DES-01 · lista de deseos local (borrador)
 * Script clásico, sin dependencias y sin red. No toca carrito, checkout ni cobros.
 * Expone globalThis.RioDeseos (núcleo puro + montaje de UI).
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (!root) { return; }
  if (!root.RioDeseos) { root.RioDeseos = api; }
  root.RioDeseos.autoInit(root);
}(typeof globalThis !== 'undefined' ? globalThis : (typeof self !== 'undefined' ? self : this), function () {
  'use strict';

  var VERSION = 'DEV-DES-01';
  var SCHEMA = 'rio.deseos.draft.v1';
  var STORAGE_KEY = 'rio-deseos:draft:v1';
  var CURRENCY = 'MXN';
  var MAX_LINES = 5;
  var MAX_QTY = 99;
  var MAX_LABEL = 200;
  var MAX_URL = 2048;
  var CONTRIBUTIONS_ENABLED = false; // Ruta C: capacidad de aportes apagada.
  var FIXTURE_CONSENT_VERSION = 'fixture-consent-v0';
  var GID_VARIANT = 'gid://shopify/ProductVariant/';
  var GID_PRODUCT = 'gid://shopify/Product/';
  var DIGITS_RE = /^[1-9][0-9]{0,39}$/;
  var STATE_RE = /^[A-Z][A-Z0-9_]{0,39}$/;
  var CONSENT_RE = /^[A-Za-z0-9._-]{1,64}$/;

  var MESSAGES = {
    ID_INVALID: 'La variante no es válida.',
    ID_NOT_STRING: 'El identificador de la variante debe ser texto.',
    LABEL_INVALID: 'Falta el nombre del producto.',
    QTY_INVALID: 'La cantidad debe ser un número entero entre 1 y 99.',
    QTY_MAX: 'No se puede pasar de 99 piezas por producto.',
    LIMIT_REACHED: 'Tu lista ya tiene 5 productos. Quita uno para añadir otro.',
    VARIANT_SOLD_OUT: 'Esta variante está agotada.',
    CURRENCY_UNSUPPORTED: 'La lista de deseos solo funciona en pesos mexicanos (MXN).',
    NOT_FOUND: 'Ese producto ya no está en tu lista.',
    EMPTY: 'Tu lista está vacía.',
    CONSENT_REQUIRED: 'Marca la casilla de consentimiento para enviar la simulación.',
    SUBMIT_BLOCKED_AVAILABILITY: 'Quita los productos agotados o no disponibles antes de enviar.',
    SUMMARY_INVALID: 'La respuesta de revisión no es válida.',
    STORAGE_UNAVAILABLE: 'No se pudo guardar el borrador en este navegador.',
    LIVE_DISABLED: 'El envío real está desactivado.',
    DRAFT_CORRUPT: 'El borrador guardado estaba dañado y se reinició.'
  };

  function fail(code) {
    return { ok: false, error: code, message: MESSAGES[code] || code };
  }

  // ---------- Normalización de entradas ----------

  // Los IDs se conservan como texto: nunca se convierten a Number (pierden precisión).
  function canonicalId(value, prefix) {
    if (typeof value !== 'string') { return fail('ID_NOT_STRING'); }
    var digits = value.indexOf(prefix) === 0 ? value.slice(prefix.length) : value;
    if (!DIGITS_RE.test(digits)) { return fail('ID_INVALID'); }
    return { ok: true, value: digits };
  }

  function parseQuantity(input) {
    var n;
    if (typeof input === 'number') {
      n = input;
    } else if (typeof input === 'string') {
      var s = input.trim();
      if (!/^[0-9]{1,3}$/.test(s)) { return fail('QTY_INVALID'); }
      n = parseInt(s, 10);
    } else {
      return fail('QTY_INVALID');
    }
    if (!Number.isInteger(n) || n < 1 || n > MAX_QTY) { return fail('QTY_INVALID'); }
    return { ok: true, value: n };
  }

  // Sustituye caracteres de control (códigos 0–31 y 127) por espacios.
  // Se hace por código de carácter, sin secuencias de escape en el fuente.
  function stripControls(value) {
    var out = '';
    for (var i = 0; i < value.length; i += 1) {
      var c = value.charCodeAt(i);
      out += (c < 32 || c === 127) ? ' ' : value.charAt(i);
    }
    return out;
  }

  function cleanLabel(value) {
    if (typeof value !== 'string') { return null; }
    var s = stripControls(value).trim();
    if (!s) { return null; }
    return s.length > MAX_LABEL ? s.slice(0, MAX_LABEL) : s;
  }

  function cleanImageUrl(value) {
    if (typeof value !== 'string') { return null; }
    var s = value.trim();
    if (!s || s.length > MAX_URL) { return null; }
    if (!/^(https:)?\/\/[^\s"'<>\\/][^\s"'<>\\]*$/.test(s)) { return null; }
    return s;
  }

  function cleanPriceMinor(value) {
    var n = value;
    if (typeof value === 'string') {
      var s = value.trim();
      if (!/^[0-9]{1,15}$/.test(s)) { return null; }
      n = parseInt(s, 10);
    }
    return (typeof n === 'number' && Number.isSafeInteger(n) && n >= 0) ? n : null;
  }

  function cleanCurrency(value) {
    return typeof value === 'string' ? value.trim().toUpperCase() : '';
  }

  function cleanAvailable(value) {
    return value === true || value === 'true';
  }

  function normalizeItem(item) {
    if (!item || typeof item !== 'object') { return fail('ID_INVALID'); }
    var id = canonicalId(item.variantId, GID_VARIANT);
    if (!id.ok) { return id; }
    var productId = null;
    if (item.productId !== undefined && item.productId !== null && item.productId !== '') {
      var p = canonicalId(item.productId, GID_PRODUCT);
      if (!p.ok) { return p; }
      productId = p.value;
    }
    var label = cleanLabel(item.label);
    if (!label) { return fail('LABEL_INVALID'); }
    return {
      ok: true,
      value: {
        variantId: id.value,
        productId: productId,
        label: label,
        imageUrl: cleanImageUrl(item.imageUrl),
        unitPriceMinor: cleanPriceMinor(item.unitPriceMinor),
        currency: cleanCurrency(item.currency),
        available: cleanAvailable(item.available)
      }
    };
  }

  // ---------- Borrador ----------

  function emptyDraft() {
    return { schema: SCHEMA, currency: CURRENCY, revision: 0, lines: [] };
  }

  function lineFrom(v, quantity) {
    return {
      variantId: v.variantId,
      productId: v.productId,
      label: v.label,
      imageUrl: v.imageUrl,
      unitPriceMinor: v.unitPriceMinor,
      quantity: quantity
    };
  }

  function cloneDraft(draft) {
    var d = emptyDraft();
    d.revision = draft && Number.isSafeInteger(draft.revision) ? draft.revision : 0;
    d.lines = (draft && Array.isArray(draft.lines) ? draft.lines : []).map(function (l) {
      return lineFrom(l, l.quantity);
    });
    return d;
  }

  function findIndex(draft, variantId) {
    for (var i = 0; i < draft.lines.length; i += 1) {
      if (draft.lines[i].variantId === variantId) { return i; }
    }
    return -1;
  }

  function addItem(draft, item, quantity) {
    var n = normalizeItem(item);
    if (!n.ok) { return n; }
    if (n.value.currency !== CURRENCY) { return fail('CURRENCY_UNSUPPORTED'); }
    if (!n.value.available) { return fail('VARIANT_SOLD_OUT'); }
    var q = parseQuantity(quantity);
    if (!q.ok) { return q; }
    var next = cloneDraft(draft);
    var idx = findIndex(next, n.value.variantId);
    if (idx >= 0) {
      var total = next.lines[idx].quantity + q.value;
      if (total > MAX_QTY) { return fail('QTY_MAX'); }
      next.lines[idx] = lineFrom(n.value, total);
      next.revision += 1;
      return { ok: true, draft: next, merged: true };
    }
    if (next.lines.length >= MAX_LINES) { return fail('LIMIT_REACHED'); }
    next.lines.push(lineFrom(n.value, q.value));
    next.revision += 1;
    return { ok: true, draft: next, merged: false };
  }

  function setQuantity(draft, variantId, quantity) {
    var id = canonicalId(variantId, GID_VARIANT);
    if (!id.ok) { return id; }
    var q = parseQuantity(quantity);
    if (!q.ok) { return q; }
    var next = cloneDraft(draft);
    var idx = findIndex(next, id.value);
    if (idx < 0) { return fail('NOT_FOUND'); }
    next.lines[idx].quantity = q.value;
    next.revision += 1;
    return { ok: true, draft: next };
  }

  function removeLine(draft, variantId) {
    var id = canonicalId(variantId, GID_VARIANT);
    if (!id.ok) { return id; }
    var next = cloneDraft(draft);
    var idx = findIndex(next, id.value);
    if (idx < 0) { return fail('NOT_FOUND'); }
    next.lines.splice(idx, 1);
    next.revision += 1;
    return { ok: true, draft: next };
  }

  // Estado por línea: AVAILABLE | SOLD_OUT | MISSING (variante ausente del producto) | UNVERIFIED.
  function availability(draft, catalog) {
    var out = Object.create(null);
    var known = Object.create(null);
    var pid = null;
    if (catalog && typeof catalog.productId === 'string') {
      var p = canonicalId(catalog.productId, GID_PRODUCT);
      if (p.ok) { pid = p.value; }
    }
    var variants = catalog && Array.isArray(catalog.variants) ? catalog.variants : [];
    variants.forEach(function (v) {
      var id = canonicalId(v && v.variantId, GID_VARIANT);
      if (id.ok) { known[id.value] = cleanAvailable(v.available); }
    });
    draft.lines.forEach(function (l) {
      var s = 'UNVERIFIED';
      if (Object.prototype.hasOwnProperty.call(known, l.variantId)) {
        s = known[l.variantId] ? 'AVAILABLE' : 'SOLD_OUT';
      } else if (pid !== null && l.productId === pid) {
        s = 'MISSING';
      }
      out[l.variantId] = s;
    });
    return out;
  }

  // Precio orientativo: nunca es cotización ni se envía como importe.
  function estimate(draft) {
    var total = 0;
    var complete = true;
    draft.lines.forEach(function (l) {
      if (l.unitPriceMinor === null) { complete = false; return; }
      total += l.unitPriceMinor * l.quantity;
    });
    return { currency: CURRENCY, provisional: true, totalMinor: total, complete: complete };
  }

  function formatMinor(minor) {
    if (!Number.isSafeInteger(minor) || minor < 0) { return '—'; }
    var pesos = Math.floor(minor / 100);
    var cents = minor % 100;
    var digits = String(pesos).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return '$' + digits + '.' + (cents < 10 ? '0' : '') + cents + ' MXN';
  }

  function serializeDraft(draft) {
    var d = cloneDraft(draft);
    return JSON.stringify({ schema: SCHEMA, currency: CURRENCY, revision: d.revision, lines: d.lines });
  }

  function parseDraft(raw) {
    if (raw === null || raw === undefined || raw === '') {
      return { draft: emptyDraft(), recovered: false };
    }
    var data;
    try {
      data = JSON.parse(raw);
    } catch (e) {
      return { draft: emptyDraft(), recovered: true, error: 'DRAFT_CORRUPT' };
    }
    if (!data || typeof data !== 'object' || data.schema !== SCHEMA ||
        data.currency !== CURRENCY || !Array.isArray(data.lines)) {
      return { draft: emptyDraft(), recovered: true, error: 'DRAFT_CORRUPT' };
    }
    var d = emptyDraft();
    var dropped = false;
    d.revision = Number.isSafeInteger(data.revision) && data.revision >= 0 ? data.revision : 0;
    data.lines.forEach(function (l) {
      var src = l && typeof l === 'object' ? l : {};
      var n = normalizeItem({
        variantId: src.variantId,
        productId: src.productId,
        label: src.label,
        imageUrl: src.imageUrl,
        unitPriceMinor: src.unitPriceMinor,
        currency: CURRENCY,
        available: true
      });
      var q = parseQuantity(src.quantity);
      if (!n.ok || !q.ok || findIndex(d, n.value.variantId) >= 0 || d.lines.length >= MAX_LINES) {
        dropped = true;
        return;
      }
      d.lines.push(lineFrom(n.value, q.value));
    });
    return dropped ? { draft: d, recovered: true, error: 'DRAFT_CORRUPT' } : { draft: d, recovered: false };
  }

  function loadDraft(storage) {
    var raw = null;
    try {
      raw = storage ? storage.getItem(STORAGE_KEY) : null;
    } catch (e) {
      return { draft: emptyDraft(), recovered: false, error: 'STORAGE_UNAVAILABLE' };
    }
    return parseDraft(raw);
  }

  function saveDraft(storage, draft) {
    try {
      if (!storage) { return fail('STORAGE_UNAVAILABLE'); }
      storage.setItem(STORAGE_KEY, serializeDraft(draft));
      return { ok: true };
    } catch (e) {
      return fail('STORAGE_UNAVAILABLE');
    }
  }

  // ---------- Contrato con el servidor (futuro) ----------

  // Carga para POST /v1/lists y /v1/lists/{id}/submit: solo variantes y cantidades.
  // Sin precios ni importes del navegador; la referencia la deriva el servidor.
  function buildSubmission(draft, options) {
    var opts = options || {};
    if (!draft.lines.length) { return fail('EMPTY'); }
    var consent = typeof opts.consentVersion === 'string' && CONSENT_RE.test(opts.consentVersion)
      ? opts.consentVersion : null;
    if (!consent) { return fail('CONSENT_REQUIRED'); }
    var st = opts.statuses || {};
    for (var i = 0; i < draft.lines.length; i += 1) {
      var s = st[draft.lines[i].variantId];
      if (s === 'SOLD_OUT' || s === 'MISSING') { return fail('SUBMIT_BLOCKED_AVAILABILITY'); }
    }
    return {
      ok: true,
      payload: {
        revision: draft.revision,
        consentVersion: consent,
        currency: CURRENCY,
        lines: draft.lines.map(function (l) {
          return { variantId: GID_VARIANT + l.variantId, quantity: l.quantity };
        })
      }
    };
  }

  function minorOk(v) {
    return typeof v === 'number' && Number.isSafeInteger(v) && v >= 0;
  }

  // Lista blanca del summary del servidor: cualquier otro campo (dirección, GID de pedido,
  // aportantes, etc.) se descarta y nunca llega a la interfaz.
  function sanitizeSummary(s) {
    if (!s || typeof s !== 'object') { return fail('SUMMARY_INVALID'); }
    if (typeof s.state !== 'string' || !STATE_RE.test(s.state)) { return fail('SUMMARY_INVALID'); }
    if (typeof s.asOf !== 'string' || s.asOf.length > 40 || isNaN(Date.parse(s.asOf))) { return fail('SUMMARY_INVALID'); }
    if (typeof s.provisional !== 'boolean') { return fail('SUMMARY_INVALID'); }
    if (!minorOk(s.targetMinor) || !minorOk(s.appliedMinor) || s.appliedMinor > s.targetMinor) { return fail('SUMMARY_INVALID'); }
    if (!Array.isArray(s.lines) || s.lines.length > 50) { return fail('SUMMARY_INVALID'); }
    var lines = [];
    for (var i = 0; i < s.lines.length; i += 1) {
      var x = s.lines[i] || {};
      var label = cleanLabel(x.label);
      if (!label || !minorOk(x.targetMinor) || !minorOk(x.appliedMinor) || x.appliedMinor > x.targetMinor) {
        return fail('SUMMARY_INVALID');
      }
      lines.push({ label: label, targetMinor: x.targetMinor, appliedMinor: x.appliedMinor });
    }
    return {
      ok: true,
      summary: {
        state: s.state,
        asOf: s.asOf,
        provisional: s.provisional,
        targetMinor: s.targetMinor,
        appliedMinor: s.appliedMinor,
        lines: lines
      }
    };
  }

  // Adaptador FIXTURE: simulación local etiquetada. No envía nada a ningún servidor.
  function createFixtureAdapter(catalog, now) {
    var prices = Object.create(null);
    (Array.isArray(catalog) ? catalog : []).forEach(function (v) {
      var id = canonicalId(v && v.variantId, GID_VARIANT);
      if (id.ok) {
        prices[id.value] = { priceMinor: cleanPriceMinor(v.priceMinor), label: cleanLabel(v.label) };
      }
    });
    return {
      kind: 'FIXTURE',
      live: false,
      label: 'SIMULACIÓN · no se envía nada a ningún servidor',
      submit: function (payload) {
        if (!payload || !Array.isArray(payload.lines) || !payload.lines.length) { return fail('EMPTY'); }
        var total = 0;
        var lines = payload.lines.map(function (l) {
          var id = canonicalId(l && l.variantId, GID_VARIANT);
          var entry = id.ok ? prices[id.value] : undefined;
          var unit = entry && entry.priceMinor !== null ? entry.priceMinor : 0;
          var target = unit * l.quantity;
          total += target;
          return {
            label: (entry && entry.label) || 'Variante no verificada en la simulación',
            targetMinor: target,
            appliedMinor: 0
          };
        });
        var at = typeof now === 'function' ? now() : new Date();
        return sanitizeSummary({
          state: 'FIXTURE_EN_REVISION',
          asOf: at.toISOString(),
          provisional: true,
          targetMinor: total,
          appliedMinor: 0,
          lines: lines
        });
      }
    };
  }

  // Adaptador LIVE: deshabilitado. No contiene código de red; cualquier envío falla cerrado.
  function createLiveAdapter() {
    return {
      kind: 'LIVE',
      live: true,
      enabled: false,
      endpoints: { create: 'POST /v1/lists', submit: 'POST /v1/lists/{id}/submit' },
      submit: function () { return fail('LIVE_DISABLED'); }
    };
  }

  // ---------- Interfaz (DOM) ----------

  var mountCounter = 0;

  function mount(container, env) {
    if (!container || container.getAttribute('data-rio-deseo-ready') === 'true') { return null; }
    var e = env || {};
    var doc = e.document;
    if (!doc) { return null; }
    container.setAttribute('data-rio-deseo-ready', 'true');
    mountCounter += 1;
    var uid = 'rd' + mountCounter;
    var storage = e.storage || null;
    var now = typeof e.now === 'function' ? e.now : function () { return new Date(); };

    function q(sel) { return container.querySelector(sel); }
    var els = {
      form: q('[data-rio-deseo-form]'),
      variant: q('[data-rio-deseo-variant]'),
      qty: q('[data-rio-deseo-qty]'),
      add: q('[data-rio-deseo-add]'),
      status: q('[data-rio-deseo-status]'),
      list: q('[data-rio-deseo-list]'),
      count: q('[data-rio-deseo-count]'),
      total: q('[data-rio-deseo-total]'),
      fixture: q('[data-rio-deseo-fixture]'),
      consent: q('[data-rio-deseo-consent]'),
      submit: q('[data-rio-deseo-submit]'),
      summary: q('[data-rio-deseo-summary]')
    };
    var fixtureOn = container.getAttribute('data-fixture-demo') === 'true';
    var pageCurrency = cleanCurrency(container.getAttribute('data-currency'));
    var productId = container.getAttribute('data-product-id');
    var catalog = readCatalog();
    var loaded = loadDraft(storage);
    var state = { draft: loaded.draft };

    function readCatalog() {
      var list = [];
      if (!els.variant) { return list; }
      var opts = els.variant.querySelectorAll('option');
      for (var i = 0; i < opts.length; i += 1) {
        var o = opts[i];
        list.push({
          variantId: o.getAttribute('value'),
          productId: productId,
          label: o.getAttribute('data-label'),
          imageUrl: o.getAttribute('data-image'),
          unitPriceMinor: o.getAttribute('data-price-minor'),
          priceMinor: o.getAttribute('data-price-minor'),
          currency: pageCurrency,
          available: o.getAttribute('data-available')
        });
      }
      return list;
    }

    function selectedItem() {
      if (!els.variant) { return null; }
      var v = els.variant.value;
      for (var i = 0; i < catalog.length; i += 1) {
        if (catalog[i].variantId === v) { return catalog[i]; }
      }
      return null;
    }

    function announce(text) {
      if (els.status) { els.status.textContent = text; }
    }

    function clear(node) {
      while (node.firstChild) { node.removeChild(node.firstChild); }
    }

    function el(tag, cls, text) {
      var n = doc.createElement(tag);
      if (cls) { n.setAttribute('class', cls); }
      if (text !== undefined) { n.textContent = text; }
      return n;
    }

    function commit(next, successText) {
      state.draft = next;
      var saved = saveDraft(storage, state.draft);
      render();
      announce(saved.ok ? successText : successText + ' ' + saved.message);
    }

    function renderLine(l, status) {
      var li = el('li', 'rio-deseo__line');
      li.setAttribute('data-variant-id', l.variantId);
      if (l.imageUrl) {
        var img = el('img', 'rio-deseo__thumb');
        img.setAttribute('src', l.imageUrl);
        img.setAttribute('alt', '');
        img.setAttribute('width', '64');
        img.setAttribute('height', '64');
        img.setAttribute('loading', 'lazy');
        li.appendChild(img);
      }
      var info = el('div', 'rio-deseo__info');
      info.appendChild(el('p', 'rio-deseo__name', l.label));
      info.appendChild(el('p', 'rio-deseo__price', l.unitPriceMinor === null
        ? 'Precio no disponible'
        : 'Precio orientativo: ' + formatMinor(l.unitPriceMinor) + ' c/u'));
      if (status === 'SOLD_OUT' || status === 'MISSING') {
        info.appendChild(el('p', 'rio-deseo__badge',
          status === 'SOLD_OUT' ? 'Agotado' : 'Esta variante ya no existe'));
      }
      li.appendChild(info);

      var controls = el('div', 'rio-deseo__controls');
      var qid = 'rio-deseo-qty-' + uid + '-' + l.variantId;
      var lab = el('label', 'rio-deseo__sr', 'Cantidad de ' + l.label);
      lab.setAttribute('for', qid);
      var input = el('input', 'rio-deseo__qty');
      input.setAttribute('id', qid);
      input.setAttribute('type', 'number');
      input.setAttribute('inputmode', 'numeric');
      input.setAttribute('min', '1');
      input.setAttribute('max', String(MAX_QTY));
      input.setAttribute('step', '1');
      input.value = String(l.quantity);
      input.addEventListener('change', function () {
        var r = setQuantity(state.draft, l.variantId, input.value);
        if (!r.ok) {
          input.value = String(l.quantity);
          announce(r.message);
          return;
        }
        commit(r.draft, 'Cantidad actualizada: ' + l.label + '.');
      });
      var rm = el('button', 'rio-deseo__remove', 'Quitar');
      rm.setAttribute('type', 'button');
      rm.setAttribute('aria-label', 'Quitar ' + l.label + ' de la lista');
      rm.addEventListener('click', function () {
        var r = removeLine(state.draft, l.variantId);
        if (!r.ok) { announce(r.message); return; }
        commit(r.draft, 'Quitamos ' + l.label + ' de tu lista.');
        if (els.add && typeof els.add.focus === 'function') { els.add.focus(); }
      });
      controls.appendChild(lab);
      controls.appendChild(input);
      controls.appendChild(rm);
      li.appendChild(controls);
      return li;
    }

    function render() {
      var statuses = availability(state.draft, { productId: productId, variants: catalog });
      state.statuses = statuses;
      if (els.list) {
        clear(els.list);
        state.draft.lines.forEach(function (l) {
          els.list.appendChild(renderLine(l, statuses[l.variantId]));
        });
      }
      if (els.count) {
        els.count.textContent = state.draft.lines.length
          ? state.draft.lines.length + ' de ' + MAX_LINES + ' productos'
          : 'Tu lista de deseos está vacía.';
      }
      if (els.total) {
        var est = estimate(state.draft);
        els.total.textContent = state.draft.lines.length
          ? 'Total orientativo: ' + formatMinor(est.totalMinor) +
            (est.complete ? '' : ' (sin contar productos sin precio)') +
            '. No es una cotización ni un cobro.'
          : '';
      }
      if (els.submit) { els.submit.disabled = !state.draft.lines.length; }
    }

    function renderSummary(s) {
      if (!els.summary) { return; }
      clear(els.summary);
      els.summary.appendChild(el('p', 'rio-deseo__summary-title',
        'Resumen SIMULADO (' + s.state + (s.provisional ? ', provisional' : '') + ')'));
      els.summary.appendChild(el('p', null,
        'Meta: ' + formatMinor(s.targetMinor) + ' · Aplicado: ' + formatMinor(s.appliedMinor)));
      var ul = el('ul', 'rio-deseo__summary-lines');
      s.lines.forEach(function (x) {
        ul.appendChild(el('li', null, x.label + ': ' + formatMinor(x.targetMinor)));
      });
      els.summary.appendChild(ul);
      els.summary.appendChild(el('p', 'rio-deseo__note', 'Corte: ' + s.asOf + '. Nada se envió a ningún servidor.'));
    }

    function onAdd(ev) {
      if (ev && typeof ev.preventDefault === 'function') { ev.preventDefault(); }
      var item = selectedItem();
      if (!item) { announce(MESSAGES.ID_INVALID); return; }
      var r = addItem(state.draft, item, els.qty ? els.qty.value : '1');
      if (!r.ok) { announce(r.message); return; }
      var label = cleanLabel(item.label);
      commit(r.draft, (r.merged ? 'Actualizamos la cantidad de ' : 'Añadimos ') + label + ' a tu lista de deseos.');
    }

    function onFixtureSubmit() {
      if (!fixtureOn) { return; }
      var consent = els.consent && els.consent.checked ? FIXTURE_CONSENT_VERSION : null;
      var b = buildSubmission(state.draft, { consentVersion: consent, statuses: state.statuses });
      if (!b.ok) { announce(b.message); return; }
      var adapter = createFixtureAdapter(catalog, now);
      var r = adapter.submit(b.payload);
      if (!r.ok) { announce(r.message); return; }
      renderSummary(r.summary);
      announce('Simulación completada: no se envió nada a ningún servidor.');
    }

    if (els.fixture) { els.fixture.hidden = !fixtureOn; }
    if (els.form) { els.form.addEventListener('submit', onAdd); }
    if (els.submit) { els.submit.addEventListener('click', onFixtureSubmit); }
    render();
    if (pageCurrency !== CURRENCY) {
      announce(MESSAGES.CURRENCY_UNSUPPORTED);
    } else if (loaded.error === 'DRAFT_CORRUPT') {
      announce(MESSAGES.DRAFT_CORRUPT);
      saveDraft(storage, state.draft);
    }

    return {
      getDraft: function () { return cloneDraft(state.draft); },
      getStatuses: function () { return state.statuses; },
      render: render
    };
  }

  function getStorage(root) {
    try { return root.localStorage || null; } catch (e) { return null; }
  }

  function autoInit(root) {
    var doc = root && root.document;
    if (!doc || typeof doc.querySelectorAll !== 'function') { return 0; }
    function run() {
      var nodes = doc.querySelectorAll('[data-rio-deseo]');
      var count = 0;
      for (var i = 0; i < nodes.length; i += 1) {
        if (mount(nodes[i], { document: doc, storage: getStorage(root) })) { count += 1; }
      }
      return count;
    }
    if (typeof doc.addEventListener === 'function') {
      doc.addEventListener('shopify:section:load', run); // editor de temas
    }
    if (doc.readyState === 'loading') {
      doc.addEventListener('DOMContentLoaded', run);
      return 0;
    }
    return run();
  }

  return Object.freeze({
    VERSION: VERSION,
    SCHEMA: SCHEMA,
    STORAGE_KEY: STORAGE_KEY,
    CURRENCY: CURRENCY,
    MAX_LINES: MAX_LINES,
    MAX_QTY: MAX_QTY,
    CONTRIBUTIONS_ENABLED: CONTRIBUTIONS_ENABLED,
    FIXTURE_CONSENT_VERSION: FIXTURE_CONSENT_VERSION,
    MESSAGES: MESSAGES,
    canonicalId: canonicalId,
    parseQuantity: parseQuantity,
    normalizeItem: normalizeItem,
    emptyDraft: emptyDraft,
    addItem: addItem,
    setQuantity: setQuantity,
    removeLine: removeLine,
    availability: availability,
    estimate: estimate,
    formatMinor: formatMinor,
    serializeDraft: serializeDraft,
    parseDraft: parseDraft,
    loadDraft: loadDraft,
    saveDraft: saveDraft,
    buildSubmission: buildSubmission,
    sanitizeSummary: sanitizeSummary,
    createFixtureAdapter: createFixtureAdapter,
    createLiveAdapter: createLiveAdapter,
    mount: mount,
    autoInit: autoInit
  });
}));
