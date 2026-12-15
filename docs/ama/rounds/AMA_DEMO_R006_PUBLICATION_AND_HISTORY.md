# AMA · DEMO R006 — Publicación, revisiones e historial
Fecha: 2026-12-15
Estado: IMPLEMENTED_LOCAL / TEST_PASS_IN_SCOPE / PUBLIC_READBACK_PASS / NOT_DEPLOYED
Base R005: 64133d19bf08f7adf111645e00ec594c69d3d356, blob local recuperado idéntico 2a0cd4a241dea9a652fbbcf6850022bf15079f15. R006 HTML: ama/demo/r006/index.html, commit 1debdf73c3484a12e367331ba2db2cfe6687b875, blob 292ed59c48a3ccb848a2f7b3c1e1a9003dc324c0; 58284 bytes; SHA-256 6bb885b1a43c1c8ad6dab6aa2fd8847a87a8550ffd4131942e23aef99528effd; readback exacto y blob local igual.

## Implementación
Beneficiario genérico para sí u otra persona, consentimiento simulado obligatorio para tercera persona, sin identificadores ni datos de entrega. Notas públicas explícitas por artículo separadas de notas privadas. Vista previa obligatoria y confirmación posterior; token local vincula revisión, historia, nombre, destino, notas, precios, cantidades y stock. Cambios de borrador, precio o revisión invalidan la confirmación. Guardado registra revisiones de selección, metadatos, descripción, estado y datos de publicación sin copiar dinero; render idéntico no consume revisión. Restaurar selección y datos privados crea nueva revisión privada, valida stock y revisión esperada; no restaura aportes ni pedidos. Filtros privado/público/archivado y nombre. Eliminación lógica con constancia histórica exige sesión de demo, carrito no público y sin obligaciones; conserva registro y reselecciona carrito activo. Ante cambios materiales de nombre/selección de publicación, pausa y requiere nueva vista previa. Se conserva R005, incluida reprecificación y agotados, tres mercados independientes y marca estática. Se añade cartId a pedidos nuevos para preservar relación de historial; para pedidos antiguos sin ID se usa coincidencia conservadora de nombre, no se acredita migración de identidad.

## Verificación ejecutada
Node 2/2 sintaxis; Chromium offline con HTML exacto set_content y localStorage simulado. 43/43 regresiones R005 (adaptadas al nuevo paso de confirmación), 30/30 casos nuevos. Primer intento de batería nueva abortó al intentar pulsar eliminación con panel de historial cerrado por render después de login; se reabrió el panel en el runner y se repitió. Cero errores JS y solicitudes externas observados en recorridos finales; seis vistas de 375px sin desbordamiento en regresión. No se suman las dos baterías como 73 requisitos únicos.
01. PASS — initial history
02. PASS — idempotent unchanged render
03. PASS — login required for preview
04. PASS — third party authorization required
05. PASS — preview is not publication
06. PASS — preview shows beneficiary, note, objective
07. PASS — preview excludes private data
08. PASS — changed draft invalidates preview
09. PASS — price change invalidates confirmation
10. PASS — explicit publish with exact preview
11. PASS — public projection visible
12. PASS — public projection private notes excluded
13. PASS — cannot delete public cart
14. PASS — explicit withdrawal
15. PASS — edit increments revision
16. PASS — stale revision rejected
17. PASS — restore selection creates new revision
18. PASS — restore does not publish or fund
19. PASS — history restore rejects insufficient stock
20. PASS — public filter excludes private
21. PASS — personal name and visibility filters
22. PASS — delete requires demo session
23. PASS — delete retains historical record
24. PASS — active cart reselected
25. PASS — material edit pauses public cart
26. PASS — funded cart restore denied
27. PASS — funded cart delete denied
28. PASS — archived deletion retains tombstone
29. PASS — no runtime errors
30. PASS — no external requests
Recibos locales AMA_R006_TESTS.json (SHA-256 80a3b099a75995b9ccb4c07af4749edaa11973188a12e9ad49bed2e757b83411) y AMA_R006_REGRESSION.json (SHA-256 59788ed6598b8fa5a0caba743dc8dede358a2377637fc9f848e1fc853cd5da45); runners locales no persistidos en GitHub en esta ronda. No se acredita apertura file://, persistencia nativa tras recarga, concurrencia real ni CI Cero global.

## Reconciliación de árbol
ama/config/AMA_FLOW_TREE_R006_DELTA01.json, commit 74a6db5d49f1ac5d3c655b156a104e00f70e9266, readback exacto. 103 nodos (nuevo SELL.MARKET), 46 transiciones, 26 guardas, 30 nodos de edición, seis rutas hash, validación estructural PASS. No cambia la identidad de otros nodos; auditoría de 102 nodos R004 se conserva histórica, no se infiere cobertura global nueva. DELTA de editor: beneficiario, notas públicas, vista previa, historial, restauración, eliminación y filtro ahora presentes en demo; control de revisión y publicación todavía parciales por falta de servidor y proyección persistida independiente.

## Decisiones de diseño y residuos
Bloqueo conservador de restaurar/eliminar carritos con cualquier historial de incidencias, aporte, publicación activa o pedido asociado; no se reclama que toda incidencia resuelta constituya obligación legal. Eliminación lógica no es borrado de datos; el histórico local no tiene aún política de retención o límites. Pausa ante cambios materiales y consentimiento de ejemplo no equivalen a consentimiento real. Falta aislamiento de titulares, concurrencia, proyecciones versionadas persistidas en backend, recuperación de formularios, decisiones de catálogo y cotizaciones avanzadas, logística, laboratorio sintético de conciliación y reasignación, mascota histórica completa, CI y staging. Las guardas contradictorias de entrada del árbol siguen pendientes de reconciliación formal. No operaciones financieras reales, cambios de main ni producción.
