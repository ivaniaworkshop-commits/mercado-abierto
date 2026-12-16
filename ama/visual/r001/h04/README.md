# AMA VISUAL R001 · H04 — entrega

Estado: **VISUAL_CANDIDATE_PASS / READY_FOR_H00_COMPOSITION**. No se ha compuesto ni desplegado.

## Entrada
- Rama: `ama/visual-r001/h04`.
- Base observada H00: `2cc37d27b7b07faa8977e9e3fc8b3e571a0185f6` (R028, conservaba los pines funcionales de R025).
- Referencia visual: `ama/demo/r020/index.html`, blob `9bcbe97206b0da3b55c43af07a32ec69e201aadd`.
- HTML/CSS/JS autocontenido: `source/app/rio_pey_codi/static/ama/h04/visual.html`, blob `721a9971df4e922be9dadbfa8ee43ee631686483`.
- Commit probado: `25838df5196761bd591fa54b43d98281bd106dee`.

## Vista previa
Descargar visual.html desde el árbol GitHub y abrir como archivo local en Chromium. También funciona con `?preview=1`. El selector de participante, catálogo y escenarios son ficticios, en memoria, se reinician al recargar; no acceden a las API. No son una implementación paralela autorizada del motor ni prueba de persistencia.
Abrir Mis solicitudes → Material de oficina (primera partida Cuaderno profesional) para ver dos propuestas comparables; cambiar participante para responder a solicitudes; elegir y confirmar para ver pedido DRAFT ilustrativo.
No existe un despliegue público de esta página.

## Composición
Servir el HTML en la ruta visual elegida por H00 con la misma inyección de meta csrf-token ligada a AccountService que el documento H04 original. No habilitar el modo preview como sustituto de una sesión. No hay fallback a datos ficticios si falla la API. El modo HTTP normal utiliza credenciales same-origin, CSRF y claves de idempotencia. No hay cabeceras de suplantación ni roles fijados por el cliente conectado. Rutas existentes: /api/ama/v1/rfq, /account/principal, /seller/catalog y /seller/mine/{merchant} (todas bajo /api/ama/v1). Los IDs de comerciantes se muestran tal como llegan en modo conectado; no se inventan nombres. La selección de referencia de catálogo sólo ayuda a redactar la necesidad; no reserva stock.
H04 no almacena título independiente: la tarjeta usa la especificación de primera partida. Adjudicación FULL_ONLY; mercancía calculada para visualización mediante enteros BigInt, total y pedido procedentes del motor. Si las unidades difieren se advierte y no se destaca el menor precio como comparable. Disponibilidad del inventario indicada al responder, revalidación al adjudicar; no se infiere reserva. Sin cobro.

## Evidencia
CI 49721429046, job 153165689458, terminal success: node --check PASS, dos pruebas Chromium PASS en 6.89s, una vista ilustrativa escritorio/móvil, otra AccountService real de sandbox con comprador y dos proveedores. En la segunda, precio negociado 8000 centavos × 2 = 16000, logística 500, total 16500, alternativa 18000, V2_SNAPSHOT_MATCH, pedido DRAFT, recarga y DENY de consulta ajena. No se afirma cobertura exhaustiva de controles.
Artifact 16964885223, h04-visual-preview-and-evidence, 725986 B, SHA256 registrado por GitHub y log be9fea4cbc4daec3b918bc1e989a2479b17936c6c7632d9b975a09e58b385905. Incluye HTML, capturas comparison-desktop.png, comparison-mobile.png, award-engine.png, JUnit, log y SHA256SUMS. ZIP no rehash independiente ni inspección visual manual en este hilo; screenshots generados por prueba.
Run: https://github.com/ivaniaworkshop-commits/mercado-abierto/actions/runs/49721429046
Artefacto: https://github.com/ivaniaworkshop-commits/mercado-abierto/actions/runs/49721429046/artifacts/16964885223

## Límites
No main, producción, pagos, datos personales, modificación de backend/contratos ni de otras ramas. La UI histórica index.html queda intacta. H00 posee el gate de composición y la prueba intermodular final; esta CI prueba los trayectos focales indicados, no certificación de los 12 nodos completos. La búsqueda opera sobre la página cargada y permite cargar más; la selección de catálogo recupera hasta 100 referencias. No se añade título, reserva, premio parcial, operaciones de pago ni nuevas capacidades de servidor.
