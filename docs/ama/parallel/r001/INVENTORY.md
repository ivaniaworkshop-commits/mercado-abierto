# Inventario AMA · alcance C · base congelada

Commit: `f81eded0059a3170922c12fbaebcd980c5a2e02c`. SHA-256 HTML: `8a399c60e7f15d12ce217db8af98f78cd4552852777581f326807c8c5d4a7acc`.
CI histórico/privacidad/unitario: [49691035244](https://github.com/ivaniaworkshop-commits/mercado-abierto/actions/runs/49691035244) (742/742). F2E: [49691035333](https://github.com/ivaniaworkshop-commits/mercado-abierto/actions/runs/49691035333) (30/30). 772 comprobaciones, no requisitos únicos. F2E usa HTTP y localStorage nativo de un navegador; no cuentas independientes.

103/103 nodos, 46/46 transiciones, 26/26 guardas, 437/437 blobs inventariados. Los estados básicos/parciales/ausentes provienen de R019 y se actualiza evidencia material, sin reclasificación artificial. No es una auditoría individual nueva de todos los nodos. Producción: no acreditada.

| Responsable | Total | Básicos demo | Parciales | Ausentes | Guardas | Transiciones |
|---|---:|---:|---:|---:|---:|---:|
| H00 Coordinación | 2 | 2 | 0 | 0 | 1 | 0 |
| H01 Vendedor y catálogo | 10 | 4 | 3 | 3 | 3 | 4 |
| H02 Comprador, carrito y pedido | 41 | 33 | 7 | 1 | 8 | 17 |
| H03 Deseos, aportaciones y conciliación | 19 | 8 | 6 | 5 | 6 | 8 |
| H04 Cotizaciones | 12 | 8 | 2 | 2 | 2 | 8 |
| H05 Cuenta, seguridad y soporte | 19 | 2 | 7 | 10 | 6 | 9 |

## Todos los nodos
| ID | Hilo | Estado demo | Evidencia reciente o heredada | Siguiente |
|---|---|---|---|---|
| SITE | H00 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| SITE.HOME | H00 | DEMO_BASIC_PRESENT | Inicio y acceso directo alta de productos verificados; regresión de selector corregida, CI final success. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| BUY | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| BUY.CATALOG | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| BUY.CATALOG.SEARCH | H02 | DEMO_BASIC_PRESENT | R010 guest-accessible product catalog in buy workspace: accent-insensitive multi-term name/seller/category search, combined category/seller/stock/inclusive exact price filters, five sort orders, 6/12/24 page sizes, page reset/clamp, no duplicate/missing products across 25-item fixture, independent market state, deterministic calculation over 1000 synthetic records; 30/30 Chromium checks. Public seller market toolbar intentionally unchanged; no backend or scale certification. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| BUY.CATALOG.PRODUCT | H02 | DEMO_BASIC_PRESENT | Ficha pública muestra datos de alta, descripción/categoría/unidad y stock actualizado; F2E 49691035333. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| BUY.CATALOG.ADD | H02 | DEMO_BASIC_PRESENT | Cantidad 2 por ficha pública y destino explícito verificados F2E; agregar no reserva. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.LIST | H02 | DEMO_BASIC_PRESENT | R006 filtros de visibilidad, archivado y nombre. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.NEW | H02 | DEMO_BASIC_PRESENT | Carrito vacío creado por UI en F2E; persistencia local. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.SELECT | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.OPEN | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.INFO | H02 | DEMO_BASIC_PRESENT | R005 objetivo, notas y presupuesto; guardado explícito local. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.NAME | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.NOTES | H02 | DEMO_BASIC_PRESENT | R005 notas privadas y objetivo; no incluidos en proyección pública. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.BUDGET | H02 | DEMO_BASIC_PRESENT | R007 exact centavos, zero allowed, rejects fractional cents; rerun PASS. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.LINES | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.ADD | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.QTY | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.REMOVE | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.REPLACE | H02 | DEMO_BASIC_PRESENT | R005 sustitución confirmada con stock y protección de aportes. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.LINE_NOTE | H02 | DEMO_BASIC_PRESENT | B01 preserved across routes; explicit save and isolation verified. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.SORT | H02 | DEMO_BASIC_PRESENT | R008 adds category sort to original, seller, priority and name; browser category sort PASS. Synthetic six seed products have categories, others fallback Otros; no production taxonomy. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.REPRICE | H02 | DEMO_BASIC_PRESENT | R013 detects observed changes in the shared synthetic catalog, even outside lab action; per-cart and wish line price/stock/target history, exact current excess, explicit snapshot-bound review, preserves original quantities and contributions, inventory reconciliation, rejects stale review. RED R012: direct catalog price 10000, 15000 confirmed, wish public, no excess case; GREEN R013: paused, one case, 5000 excess, contributions unchanged. 27/27 new checks, 231/231 regressions. Basic local behavior only. New user requirement on authority is recorded separately; buyer-accessible QA lab isolation and actual seller authority and external catalog remain pending; review does not settle obligations. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.BULK | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.MOVE | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.COPY | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.DUPLICATE | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.MERGE | H02 | DEMO_BASIC_PRESENT | R016 private cart merge preview and explicit confirmation, snapshot of both carts and referenced seller offers, safe integer quantity/price and stock validation, conservative rejection of publication, obligations, order history, drafts, and conflicting line notes/priorities. One in-memory state replacement preserves source cart identity, destination metadata, transfers compatible line metadata, records paired merge genealogy, and tracks both revisions. Cancellation, stale state/session/catalog, and replay tested. RED R015: no preview, immediate mutation, destination note null, zero merge events; GREEN R016: preview unchanged before confirmation, compatible note retained, one event. 35/35 new checks and 323/323 regressions. No inventory reservation, payment, server transaction, cross-device ownership or concurrency accreditation. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.CLEAR | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.PUBLICATION | H03 | DEMO_BASIC_PRESENT | R017 separates confirmed public publication versions from private cart state, using explicit allowlisted snapshots with preserved title/story/beneficiary/line references and public notes. Active version pointer, supersession and inactive history; private drafts do not leak into either public wish renderer. Live seller price and simulated funding are read separately, without rewriting historical snapshots. Preview binds seller offer revision and publication state; mismatched cart confirmation denied. Material selection changes deactivate the public version; withdrawal retains history; explicit republication creates a new version. Legacy demo public data migrated as LEGACY_DEMO, not claimed as independently confirmed. RED R016 unconfirmed story visible, no version; GREEN R017 confirmed story visible, unconfirmed story absent, one version. 31/31 new checks and 358/358 regressions. Local demo only, no server owner authority, immutable database storage, moderation or real financial adjudication. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.PRIVATE | H03 | DEMO_BASIC_PRESENT | R018 explicit privacy transition from owner demo workspace, cart ID and displayed revision/ledger token bound, confirmation before mutation, cancels pending publication preview even for unfunded or already private cart, retains publication history and prevents replay. Funded withdrawal records per-line synthetic obligations and linked reconciliation case, suspends visibility and new contributions, conserves ledger, inventory, receipts and orders; blocks republication while obligations remain. RED R017 withdrawal leaves prior preview and no withdrawal event; GREEN R018 cancels preview and records event. 30/30 new checks, 389/389 historical regressions. Local withdrawal policy only; no actual cancellation settlement, refund, reassignment, verified owner identity or server authorization. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.STORY | H03 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.BENEFICIARY | H03 | DEMO_BASIC_PRESENT | R019 generic self/other beneficiary choices, simulated owner workspace guard, cart-scoped private attestation events, renewed attestation after beneficiary choice changes or draft revocation, stale preview invalidation, explicit publication links private attestation event to confirmed version. No third-party identity fields or attestation details in public projection. RED R018 self→other roundtrip reuses checked authorization and allows preview; GREEN R019 resets consent and denies preview until renewed. 28/28 new checks, 419/419 regressions. Demo declaration is not independently verified consent or real owner identity. Changing/revoking draft does not revoke a previously confirmed publication; R018 withdrawal is separate. Free text is not proven free of personal information. Server authorization, consent lifecycle and moderation pending. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.PUBLIC_NOTES | H03 | DEMO_BASIC_PRESENT | R006 notas públicas separadas y confirmadas. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.PREVIEW | H03 | DEMO_BASIC_PRESENT | R006 vista previa vinculada a precios, cantidades, destino y revisión. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.PUBLISH | H03 | PARTIAL | R020B 224/224 privacidad, 64/64 clasificador, 7/7 oráculo; preview y confirmación. Heurística local, servidor y moderación pendientes. | Completar residuos específicos de evidencia y verificar E2E |
| CART.EDIT.REVISION | H03 | PARTIAL | R006 cambios materiales pausan y revisión local; falta conciliación de cambios financiados y proyección independiente. | Completar residuos específicos de evidencia y verificar E2E |
| CART.EDIT.HISTORY | H02 | DEMO_BASIC_PRESENT | R006 historial local por revisión; retención y servidor pendientes. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.EDIT.SAVE | H02 | PARTIAL | B01 per-line note and priority draft isolated and explicit save verified; remaining forms and concurrency pending. | Completar residuos específicos de evidencia y verificar E2E |
| CART.EDIT.RESTORE | H02 | DEMO_BASIC_PRESENT | Resolved zero-funded inventory cases no longer prevent eligible restore via common guard; restore regression passes, new direct restore case for resolved incident not yet run. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.ARCHIVE | H02 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.DELETE | H02 | DEMO_BASIC_PRESENT | B03 explicit resolved inventory case permits protected tombstone retaining history; unresolved remains blocked. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| CART.FUNDING | H03 | PARTIAL | Progreso de aportes por deseo; no libro de movimientos del titular. | Completar residuos específicos de evidencia y verificar E2E |
| CART.CHECKOUT | H02 | PARTIAL | F2E deniega sin logística, acepta alternativa explícita y crea pedido simulado. No pago/identidad ni reserva real. | Completar residuos específicos de evidencia y verificar E2E |
| AUTH | H05 | PARTIAL | Interruptor de sesión; no servicio de identidad. | Completar residuos específicos de evidencia y verificar E2E |
| AUTH.SIGNUP | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| AUTH.LOGIN | H05 | PARTIAL | Sesión local simulada, no autenticación. | Completar residuos específicos de evidencia y verificar E2E |
| AUTH.VERIFY | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| AUTH.RESET | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| AUTH.RETURN | H05 | PARTIAL | Carrito local se conserva; sin reautenticación real y retorno seguro. | Completar residuos específicos de evidencia y verificar E2E |
| CHECKOUT | H02 | PARTIAL | Synthetic order includes selected logistics alternative and total; no real order or payment. | Completar residuos específicos de evidencia y verificar E2E |
| CHECKOUT.DELIVERY | H02 | PARTIAL | Logística sintética seleccionada; tarifas/proveedores reales no acreditados. | Completar residuos específicos de evidencia y verificar E2E |
| CHECKOUT.REVIEW | H02 | PARTIAL | Total de 2×12550 centavos más logística comprobado en F2E; concurrencia y caducidad servidor pendientes. | Completar residuos específicos de evidencia y verificar E2E |
| CHECKOUT.CONFIRM | H02 | PARTIAL | Pedido simulado único, stock 5→3, carrito vacío y recarga verificados; no pedido real ni servidor transaccional. | Completar residuos específicos de evidencia y verificar E2E |
| CHECKOUT.PAY | H02 | ABSENT | No se encontró implementación específica en R004. | Adaptador de prueba/estados seguros; operación real bloqueada |
| CHECKOUT.RECEIPT | H02 | PARTIAL | Pedido visible y persistente tras recarga local; no recibo verificable de pago ni tracking proveedor. | Completar residuos específicos de evidencia y verificar E2E |
| WISH | H03 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| WISH.SEARCH | H03 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| WISH.DETAIL | H03 | PARTIAL | R017 introdujo proyección versionada y tarjeta pública; ruta detalle independiente y backend pendientes (corrige descripción antigua sin promover clasificación). | Completar residuos específicos de evidencia y verificar E2E |
| WISH.CONTRIBUTE | H03 | PARTIAL | A03 stock/eligibility validated at action; whole-wish funding, concurrent reservation and independent identity pending. | Completar residuos específicos de evidencia y verificar E2E |
| WISH.REVIEW | H03 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| WISH.PAY | H03 | ABSENT | No se encontró implementación específica en R004. | Adaptador de prueba/estados seguros; operación real bloqueada |
| WISH.RECEIPT | H03 | PARTIAL | Registro local; sin evidencia bancaria, ni aislamiento de pagador. | Completar residuos específicos de evidencia y verificar E2E |
| WISH.REPORT | H03 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| RFQ | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.BROWSE | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.NEW | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.EDIT | H04 | DEMO_BASIC_PRESENT | R014 structured request items with existing seller offer references or new requested product definitions, exact integer quantity, specifications, requested deadline and delivery mode, local account guard, edit and revision history for own requests without offers, stale edit rejection, public RFQ display/search; accepted or offered requests protected. New requested definitions are stored separately in S.requestedProducts, have no commercial price/stock and never enter S.catalog. RED R013 structured control=0, definitions=0; GREEN R014 structured control=1, definitions=1, catalog unchanged. 28/28 new checks and 258/258 regressions. Legacy descriptive requests remain supported. No verified owner authority, server, native persistence or quote adjudication. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.PUBLISH | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.MINE | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.OFFERS | H04 | PARTIAL | Lista y selección simple; faltan comparación estructurada y aclaraciones. | Completar residuos específicos de evidencia y verificar E2E |
| RFQ.ACCEPT | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| RFQ.CANCEL | H04 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| RFQ.FULFILL | H04 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| SELL | H01 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| SELL.ACTIVATE | H01 | PARTIAL | Invitado rechazado, activación de vendedor de demo observada; no alta comercial real. | Completar residuos específicos de evidencia y verificar E2E |
| SELL.STORE | H01 | DEMO_BASIC_PRESENT | Acceso directo Mi tienda, activación demo y alta observados en CI F2E; no tienda independiente real. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| SELL.STORE.INFO | H01 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| SELL.CATALOG | H01 | PARTIAL | Alta, edición de stock, consulta pública y recarga comprobadas; foto, control transaccional y backend pendiente. | Completar residuos específicos de evidencia y verificar E2E |
| SELL.CATALOG.NEW | H01 | PARTIAL | F2E 49691035333: alta directa desde Inicio, nombre, centavos, stock, unidad, categoría, descripción; ficha pública y recarga verificadas. Foto propia y datos comerciales completos pendientes. | Foto local validada, SKU y alta servidor con dueño; no PII real |
| SELL.CATALOG.EDIT | H01 | DEMO_BASIC_PRESENT | R015 own seller demo offer price/stock/unit/publication editor with integer minor units, stable ID, revision token, append history, no-op idempotency, foreign/guest/wrong-route action denial. Buyer and public seller projections, RFQ references and purchase guards use published shared offers; withdrawal retains stock and cart history and creates explicit incident; republication resolves availability only, unit changes protect affected selections. QA lab absent in default commercial mode, requires explicit fixture mode before load. RED R014 lab visible, editor absent, price 12550/stock 8; GREEN R015 lab absent, editor present, price 13975/stock 6. 37/37 new checks and 286/286 regressions. All local demo only: owner of legacy offers inferred from demo store label; QA flag and simulated role are not server authorization; unit-change resolution remains pending. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| SELL.QUOTES | H04 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| SELL.QUOTES.OFFER | H04 | PARTIAL | Precio global; faltan líneas, cantidades, plazo y envío. | Completar residuos específicos de evidencia y verificar E2E |
| SELL.ORDERS | H01 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| SELL.CASH | H01 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| ACCOUNT | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| ACCOUNT.PROFILE | H05 | PARTIAL | Indicador de sesión y alta simulada; sin panel de identidad real. | Completar residuos específicos de evidencia y verificar E2E |
| ACCOUNT.CARTS | H05 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| ACCOUNT.ORDERS | H05 | PARTIAL | Historial de pedido de prueba persistente en navegador; no aislamiento de cuentas. | Completar residuos específicos de evidencia y verificar E2E |
| ACCOUNT.ORDER | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| ACCOUNT.ADDRESS | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| ACCOUNT.WISHES | H05 | PARTIAL | Deseos propios visibles al administrar carritos; no panel completo de aportaciones. | Completar residuos específicos de evidencia y verificar E2E |
| ACCOUNT.RFQS | H05 | DEMO_BASIC_PRESENT | Función o navegación básica identificada en HTML R004; no equivale a prueba individual ni producción. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |
| ACCOUNT.SECURITY | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| ACCOUNT.LOGOUT | H05 | PARTIAL | Cierra sesión de prueba; no revocación de sesión real. | Completar residuos específicos de evidencia y verificar E2E |
| HELP | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| HELP.SUPPORT | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| OPS | H05 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| OPS.MODERATION | H03 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| OPS.RECONCILE | H03 | ABSENT | No se encontró implementación específica en R004. | Implementar o recuperar candidato existente y demostrar UI/API |
| SELL.MARKET | H01 | DEMO_BASIC_PRESENT | Nuevo producto encontrado por invitado en F2E 49691035333; mismo navegador. | Preservar comportamiento; acreditar persistencia y autoridad antes de producción |

## Guardas
- G_ACCOUNT (H05): Cuenta registrada y sesión válida; no crear otra cuenta si ya existe.
- G_OWNER (H05): Cuenta válida y autorización por recurso del titular; derivar identidad del servidor.
- G_OWNER_LOCAL (H05): Carrito local del visitante o titular autorizado del carrito persistido; no confiar en owner_id del cliente.
- G_CART_CREATE (H02): Creación privada por defecto; límites de recursos configurables; persistencia de cuenta requiere sesión.
- G_CART_EDIT (H02): Titular/local; revisión esperada; cambios públicos materiales requieren conciliación; no modificar obligaciones.
- G_LINE_EDIT (H02): G_CART_EDIT; validar producto, unidad, cantidad y estado; no eliminar o alterar líneas comprometidas sin conciliación.
- G_TWO_CARTS (H02): Ambos carritos autorizados y revisiones vigentes; confirmar operación atómica; sin traslado de obligaciones o líneas comprometidas; destino compatible.
- G_COPY_LINES (H02): Lectura autorizada del origen y edición del destino; copiar solo selección, nunca aportaciones, pedido ni autorización; confirmar combinación de cantidades.
- G_NO_OBLIGATIONS (H02): Titular; confirmación explícita; revisión vigente; no destruir obligaciones, aportaciones pendientes/confirmadas ni historial de pedidos.
- G_UNPUBLISH (H03): Titular; ocultar del mercado sin destruir obligaciones; si existen aportaciones aplicar conciliación y política de cancelación antes del cambio.
- G_PUBLIC_EDIT (H03): Titular; texto seguro; revisión vigente; cambios a una publicación materialmente comprometida requieren nueva revisión y conciliación.
- G_BENEFICIARY (H03): Titular; consentimiento apropiado; no exponer identidad sensible, datos de contacto ni domicilio.
- G_PUBLISH (H03): Cuenta y titular; historia breve no vacía, carrito no vacío, autorización explícita, proyección pública y moderación; no publicar datos sensibles.
- G_IDENTITY_POLICY (H05): Política de registro y verificación vigente; sin escalamiento de privilegios; no relajar gates.
- G_SAFE_RETURN (H05): Destino local permitido; recuperar selección sin publicar automáticamente ni mezclar carritos.
- G_REVALIDATE (H02): Revalidar precios, stock, versión, entrega y total en servidor; cambios requieren nueva aceptación.
- G_ORDER (H02): Sesión, titular, autorización, idempotencia, total y entrega definitivos, inventario transaccional, aceptación y gate de lanzamiento; HOLD hasta acreditación.
- G_PAYMENT (H00): Proveedor y operación autorizados; confirmación por evidencia verificable, nunca por UI; HOLD hasta acreditación.
- G_PUBLIC_VIEW (H03): Solo proyección explícitamente publicada, no datos privados.
- G_CONTRIBUTION (H03): Cuenta válida, publicación vigente, importe positivo <= saldo disponible, reserva/idempotencia y condiciones transparentes; no afirmar pago; HOLD hasta acreditación.
- G_RFQ (H04): Titular; solicitud no vacía, publicación explícita y privacidad; no obligar a compra.
- G_QUOTE_ACCEPT (H04): Titular; oferta vigente, proveedor autorizado, condiciones y total confirmados; transición idempotente; no activar pagos sin gate.
- G_SELLER_ONBOARD (H01): Cuenta existente, alta explícita y requisitos de comercio; no conceder permisos por selección en UI.
- G_SELLER (H01): Capacidad de vendedor acreditada y autorización sobre tienda/recurso.
- G_SELLER_FINANCE (H01): G_SELLER y permiso financiero específico; no habilitar pagos reales.
- G_OPERATOR (H05): Autorización operativa independiente; sin permisos por perfil comercial.

## Transiciones
- 1. BUY.CATALOG.ADD → CART.SELECT · elegir carrito · H02
- 2. BUY.CATALOG.ADD → CART.NEW · crear otro · H02
- 3. CART.NEW → CART.EDIT · editar nuevo · H02
- 4. CART.SELECT → BUY.CATALOG · seguir explorando · H02
- 5. CART.EDIT.ADD → BUY.CATALOG · seleccionar · H02
- 6. CART.EDIT.MOVE → CART.LIST · elegir destino · H02
- 7. CART.EDIT.COPY → CART.LIST · elegir destino · H02
- 8. CART.EDIT.DUPLICATE → CART.OPEN · nuevo privado · H02
- 9. CART.EDIT.PREVIEW → CART.EDIT.PUBLISH · confirmación · H03
- 10. CART.EDIT.PUBLISH → WISH.DETAIL · publicado · H03
- 11. CART.CHECKOUT → AUTH.SIGNUP · sin cuenta · H02 → puerto H05
- 12. CART.CHECKOUT → AUTH.LOGIN · sin sesión · H02 → puerto H05
- 13. CART.CHECKOUT → CHECKOUT.DELIVERY · sesión válida · H02
- 14. AUTH.SIGNUP → AUTH.VERIFY · si requiere verificación · H05
- 15. AUTH.VERIFY → AUTH.LOGIN · según política · H05
- 16. AUTH.LOGIN → AUTH.RETURN · sesión válida · H05
- 17. AUTH.RETURN → CART.OPEN · retomar selección · H05 → puerto H02
- 18. AUTH.RETURN → CHECKOUT.DELIVERY · retomar compra autorizada · H05 → puerto H02
- 19. AUTH.RETURN → WISH.CONTRIBUTE · retomar aporte autorizado · H05 → puerto H03
- 20. CHECKOUT.DELIVERY → CHECKOUT.REVIEW · cotización disponible · H02
- 21. CHECKOUT.REVIEW → CHECKOUT.CONFIRM · aceptación explícita · H02
- 22. CHECKOUT.CONFIRM → CHECKOUT.PAY · pedido autorizado · H02
- 23. CHECKOUT.PAY → CHECKOUT.RECEIPT · resultado comprobado · H02
- 24. CHECKOUT.RECEIPT → ACCOUNT.ORDER · seguimiento · H02 → puerto H05
- 25. WISH.CONTRIBUTE → AUTH.LOGIN · si falta sesión · H03 → puerto H05
- 26. WISH.CONTRIBUTE → AUTH.SIGNUP · si falta cuenta · H03 → puerto H05
- 27. WISH.CONTRIBUTE → WISH.REVIEW · sesión válida · H03
- 28. WISH.REVIEW → WISH.PAY · aceptar · H03
- 29. WISH.PAY → WISH.RECEIPT · resultado comprobado · H03
- 30. RFQ.NEW → RFQ.PUBLISH · validar y publicar · H04
- 31. RFQ.PUBLISH → RFQ.MINE · publicado · H04
- 32. RFQ.BROWSE → SELL.QUOTES.OFFER · proveedor habilitado · H04
- 33. RFQ.OFFERS → RFQ.ACCEPT · seleccionar oferta · H04
- 34. RFQ.ACCEPT → RFQ.FULFILL · oferta aceptada · H04
- 35. RFQ.FULFILL → CHECKOUT.REVIEW · condiciones verificadas · H04 → puerto H02
- 36. SELL.ACTIVATE → SELL.STORE · alta autorizada · H01
- 37. ACCOUNT.CARTS → CART.LIST · acceso directo · H05 → puerto H02
- 38. ACCOUNT.RFQS → RFQ.MINE · acceso directo · H05 → puerto H04
- 39. ACCOUNT.WISHES → CART.FUNDING · consultar saldo propio · H05 → puerto H03
- 40. WISH → CART · espacio personal; cuenta para publicar · H03 → puerto H02
- 41. CART → WISH · volver al mercado · H02 → puerto H03
- 42. RFQ.BROWSE → RFQ.MINE · espacio propio con sesión · H04
- 43. RFQ.MINE → RFQ.BROWSE · volver al mercado · H04
- 44. SELL.MARKET → SELL.STORE · espacio propio; alta y permisos antes de operar · H01
- 45. SELL.STORE → SELL.MARKET · volver al mercado · H01
- 46. SELL.MARKET → BUY.CATALOG.ADD · producto elegible y carrito elegido · H01 → puerto H02

## Límites y capas
Backend existente en source/app (FastAPI, SQLAlchemy, Alembic, identidad y adaptadores); snapshot, no operación productiva acreditada. `FILE_INVENTORY.json` enumera los 437 blobs de la base. `INVENTORY.json` mantiene también acciones, funciones e IDs literales detectados del HTML. Los estados de producción son NOT_ACCREDITED. Gate real de pagos, proveedores y despliegue independiente y cerrado.
