# H04 R001 · Cotizaciones
Only synthetic isolated fixture. From repo root: pip install -e 'source/app[test]' playwright; python -m playwright install chromium; cd source/app; python -m pytest tests/ama_h04 -q.
For manual local harness from source/app: PYTHONPATH=tests:. python -c 'import uvicorn; from ama_h04.harness import make_app; uvicorn.run(make_app("sqlite:///h04-test.sqlite")[0],host="127.0.0.1",port=8000)'. Only use test headers in isolated harness, never production. Browser F2E injects fixture headers into separate contexts. H00 mounts static/ama/h04/index.html, wires h04.session_factory and a real principal dependency with CSRF, and exports list_rfq as rfq.list. No edits to shared shell.
Click create → publish → open as each seller → offer → buyer reload → compare → choose → confirm → accept → reload → fulfillment. Requested products have no commercial stock/price. Offer IDs and catalog IDs are distinct. Whole request award only; partial explicitly rejected. Different units may be compared only when requested unit unspecified; buyer must verify equivalence. Expiry is a deny on mutation, not an automatic persisted timer. Exact replay by actor/action/key, stale revision CAS and one transaction with draft port. Quote price is recorded in award; frozen order port does not carry it; order price bridge NOT_VERIFIED. No payment, stock mutation, provider or production. SQLite fallback for browser/HTTP; dedicated ephemeral PostgreSQL CI test (H04_PG=1) checks simultaneous competing awards and exact replay. Integrated identity/CSRF not evidenced; test headers are confined to harness. SQL migration proposal and rollback comments included.


## R002 — respuesta a Claude #7756250310

El estado EXPIRED se deriva al consultar (deadline <= reloj UTC, estado almacenado OPEN); no hay tarea programada ni escritura automática. Mercado público excluye vencidas antes de paginar; listado propio y detalle muestran EXPIRED. Los recibos idempotentes históricos conservan su respuesta original. Cancelación y renovación por edición siguen la política existente. La consulta exportada mantiene los tres argumentos congelados; un reloj de prueba puede ligarse mediante el argumento keyword-only now. En producción la consulta usa UTC real por defecto. H00 debe alinear reloj de integración si sustituye el reloj del router.

### Matriz nodo → prueba (candidata; ejecución exacta en HANDOFF)

| Nodo | Prueba HTTP / PG | Evidencia UI aislada |
|---|---|---|
| RFQ | test_vertical | test_browser_vertical: abrir pantalla, flujo |
| RFQ.BROWSE | test_vertical; test_expiry_read_projection_and_cursor | browse, exclusión al vencer |
| RFQ.NEW | test_vertical; test_guards | create, borrador |
| RFQ.EDIT | test_guards | edit, cantidad y revisión |
| RFQ.PUBLISH | test_vertical; test_private_and_catalog_guards | publish, visible en mercado |
| RFQ.MINE | test_private_and_catalog_guards; test_expiry_read_projection_and_cursor | mine, OPEN/EXPIRED/CANCELLED |
| RFQ.OFFERS | test_vertical | comparación de dos importes; aclaración HTTP |
| RFQ.ACCEPT | test_vertical; test_port_rollback; test_postgresql_concurrent_awards | elegir/confirmar/aceptar y recargar |
| RFQ.CANCEL | test_guards; test_vertical | cancelar vencida; rechazo a tercero |
| RFQ.FULFILL | test_vertical | seguimiento DRAFT y recarga |
| SELL.QUOTES | test_expiry_read_projection_and_cursor; test_private_and_catalog_guards | browse como vendedor y seleccionar solicitud |
| SELL.QUOTES.OFFER | test_vertical; test_guards; test_private_and_catalog_guards | dos propuestas, contextos separados |

Matriz 12/12 filas de trazabilidad, no 12 pruebas independientes ni certificación por nodo. Una prueba vertical cubre varios nodos. No se modifica el contrato de orders.create_draft; el puente de precio queda en H00 CONTRACT v2.


## R004 — CONTRACT v2 (candidato aislado)

Fuente H00: d7494df971da9eb5e26632020b34d9dc8785531f / CONTRACT.v2.json, blob b5dc79be7621193186e38afabb96e64c2eaccb96. Interpretación wire propuesta en buzón #7756856370: quote_total_minor = mercancía, logística y total completo separados en award; price_snapshot = {award_id,award_revision,quote_id,quote_revision,currency,quote_total_minor,lines}. award_id = operation_id; award_revision = nueva revisión RFQ; quote_id = propuesta, no ID de catálogo. H00/H02 deben reconciliar esta precisión antes de composición. No fallback v1: respuesta debe acreditar award_id, moneda MXN, total mercancía entero y snapshot exacto. La adjudicación se prepara en la misma UOW antes del puerto para comprobar procedencia; no se confirma hasta respuesta válida. Fallo revierte cuerpo, CAS, recibo y orden fixture. El cliente HTTP no proporciona precios de adjudicación. No cobros.

Reloj: h04.clock obligatorio; list_rfq requiere now explícito (503 si ausente); export de tres argumentos se liga al mismo reloj que router mediante adapter H00. El fixture usa un solo callable. No temporizador. R004 agrega pruebas de precio negociado distinto a catálogo, tampering HTTP, replay y reinicio, cinco respuestas divergentes del adapter y reloj ausente. CI exacta en HANDOFF. No prueba de H02 real ni integración.


## R005 — wire ratificado

H00 ratificó CONTRACT.v2.WIRE.json en ccb2a00f867842dcf8bd7019b4e8b4a17c77fe37, blob a7b6eb5907cb68eff10e79065f67921200ec5550, buzón #7756957146. El snapshot se ordena por offer_id único; el orden original de la propuesta se conserva. Se protege el snapshot autoritativo de alias mutables del adaptador: copia profunda de entrada y hash esperado antes de invocar. Fixture v2 exige orden canónico. Pruebas de múltiples líneas desordenadas y mutación del payload por adapter, rollback y retry. No se modifica contrato compartido ni se afirma integración H02.
