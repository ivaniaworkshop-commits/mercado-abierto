'use strict';
(() => {
  const form = document.getElementById('mita-review-form');
  if (!form) return;
  const status = document.getElementById('mita-review-status');
  const lines = document.getElementById('mita-review-lines');
  const total = document.getElementById('mita-review-total');
  const submit = form.querySelector('button[type="submit"]');
  let revision = 0, controller = null;
  const money = n => '$' + (n / 100).toFixed(2) + ' MXN';
  function invalidate() {
    ++revision;
    if (controller) controller.abort();
    lines.replaceChildren();
    total.textContent = '';
    status.textContent = 'Revisa de nuevo para actualizar el resumen.';
    submit.disabled = false;
  }
  form.addEventListener('input', invalidate);
  window.addEventListener('storage', e => { if (e.key === 'mita.guest-cart.v1' || e.key === null) invalidate(); });
  document.getElementById('mita-guest-cart').addEventListener('click', invalidate);
  document.querySelectorAll('[data-mita-add]').forEach(b => b.addEventListener('click', invalidate));
  form.addEventListener('submit', async event => {
    event.preventDefault();
    invalidate();
    const seq = revision;
    controller = new AbortController();
    const signal = controller.signal;
    submit.disabled = true;
    status.textContent = 'Verificando el catálogo actual…';
    try {
      const saved = JSON.parse(localStorage.getItem('mita.guest-cart.v1') || '[]');
      if (!Array.isArray(saved) || !saved.length || saved.length > 50) throw Error('Elige productos antes de continuar.');
      const items = saved.map(row => ({id: row.id, quantity_milli: row.quantity_milli}));
      const fields = new FormData(form);
      const response = await fetch('/v1/market/checkout-review', {
        method: 'POST', credentials: 'same-origin', cache: 'no-store', signal,
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
        body: JSON.stringify({items, alcaldia: fields.get('alcaldia'), postal_code: fields.get('postal_code')})
      });
      if (seq !== revision) return;
      if (response.status === 401 || response.status === 403) throw Error('Necesitas una cuenta y una sesión válida para comprar. Inicia sesión y conserva tu carrito.');
      if (!response.ok) throw Error('No se pudo validar la selección. Actualiza el carrito y los datos de entrega.');
      const result = await response.json();
      if (seq !== revision) return;
      if (result.status !== 'REVIEW_ONLY' || result.order_created !== false ||
          result.stock_reserved !== false || result.payment_authorized !== false ||
          result.checkout_available !== false || result.total_minor !== null ||
          !Array.isArray(result.lines) || !Number.isSafeInteger(result.subtotal_minor)) {
        throw Error('Respuesta de revisión no válida.');
      }
      for (const row of result.lines) {
        const li = document.createElement('li');
        li.textContent = row.name + ' · ' + (row.quantity_milli / 1000) + ' ' + row.unit + ' · ' + money(row.line_minor);
        lines.append(li);
      }
      total.textContent = 'Subtotal de mercancía: ' + money(result.subtotal_minor);
      status.textContent = 'Revisión de mercancía completada. Envío sin cotizar; no se ha creado un pedido ni autorizado un pago.';
    } catch (error) {
      if (seq !== revision) return;
      status.textContent = error.message;
    } finally {
      if (seq === revision) submit.disabled = false;
    }
  });
})();
