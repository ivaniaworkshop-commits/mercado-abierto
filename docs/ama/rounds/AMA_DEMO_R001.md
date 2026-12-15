# AMA · Demo funcional R001
Fecha: 2026-12-15
Estado: LOCAL_DEMO_IMPLEMENTED / CHROMIUM_IN_MEMORY_PASS / PUBLIC_READBACK_PASS / NOT_DEPLOYED
Base: 5f2b0614c8fad0172e075f280073d389ed3ff2e6 (R005A DELTA06).
Fuente: ama/demo/index.html, commit d75e7328f6ec09e278b0ad75ab88346535f37535.
Blob Git: bafbd2aab811d239124991b7f78b80fb4bfd7751. Archivo local 29,354 bytes; SHA-256 fccbd5e8722e74ecf492ce70e56af832135c639f20c088f980c4b638d1227dd5. Identidad local/GitHub verificada por blob.

## Alcance
HTML autónomo, sin dependencias de red; CSP deniega conexiones externas. Catálogo de seis productos sintéticos, tres vendedores, carritos independientes con crear, renombrar, agregar, quitar, cambiar cantidad, selección múltiple, copiar/mover/combinar, duplicar, vaciar, archivar/reabrir. Privado por defecto. Publicación voluntaria con historia no vacía y sesión de prueba. Mercado de Deseos, aportaciones sintéticas por artículo con rechazo de excedente, protección de líneas financiadas y recibos de ejemplo. Solicitudes de cotización y aceptación; perfil vendedor de prueba, alta de producto y ofertas. Checkout local requiere cuenta simulada, agrupa por vendedor y decrementa solo inventario sintético. Sin servidor ni pagos reales.

## Mascota
Geometría vectorial recuperada de R015 renderer.js (blob 0f3b7a4acb64cb686fa002788bf5b1211907a858), adaptada a logotipo estático y cabeceras, con expresión original. R013 registra diez GIF en ZIP privado, no presentes en su rama; búsqueda por nombre en Library sin resultados. No se inventan GIF ni se declaran integradas las 96 conductas R015. La primera escritura detectó error sintáctico por saltos de línea del SVG en cadenas JS; corrección d75e7328 comprobada por compilación y readback.

## Pruebas ejecutadas
- V8 con DOM y almacenamiento simulados: 17/17 PASS sobre script exacto recuperado del commit.
- Chromium local sin red, contenido HTML exacto cargado en memoria mediante set_content: 25/25 PASS. Navegación de archivo y URL sintética bloqueada por política del entorno; no se acredita apertura directa ni almacenamiento nativo tras recarga.
- Casos Chromium: catálogo/mascota, escritorio sin desbordamiento, agregar, crear/aislar, cantidad, copia, movimiento, cuenta requerida para publicar, historia obligatoria, publicar un carrito específico, aporte ficticio, rechazo de exceso, protección de línea financiada, duplicado privado sin obligaciones, crear solicitud, alta vendedor, publicar producto, presentar oferta, aceptar oferta, compra requiere cuenta, pedido multivendedor de ejemplo, almacenamiento simulado, cero errores JS, cero solicitudes externas, móvil 375 px sin desbordamiento.
- Capturas de escritorio y móvil inspeccionadas localmente. Esto no es E2E contra backend real ni CI Cero global.

## Residuos
No hay identidad real ni aislamiento entre cuentas; la sesión de demo es un interruptor local. Faltan backend/PostgreSQL, autorización real, revisiones concurrentes, historia versionada y beneficiario, cantidades fraccionarias, reglas de reprecificación y faltantes, operaciones restantes del árbol, logística cotizada, cierre de QR y conciliación/reasignación DELTA06, moderación, recuperación real, animaciones completas y pruebas de aplicación integradas. El demo rechaza aportes que excedan saldo; no simula recepción bancaria tardía ni reasignación. No modificar main, producción, datos reales, permisos ni pagos. Siguiente ronda: DEMO R002, ampliar editor y escenarios de decisiones, además de recuperar los recursos históricos de mascota si están disponibles.
