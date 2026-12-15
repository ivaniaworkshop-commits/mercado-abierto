# MITA · Guest Checkout · R003
Fecha: 2026-12-15
Estado: IMPLEMENTED_STAGING / CORE_TESTED_V8 / READBACK_VERIFIED / INTEGRATION_NOT_RUN / NOT_DEPLOYED
Predecesor público R002: bce57041704d4e40e08428118d1716839a3becce.

## Delta
- Carrito invitado en /tienda: agregar, editar cantidades, quitar, vaciar y volver a consultar precios. Selecciones persistidas en localStorage del mismo origen (solo identificador de producto y cantidad en milésimas); sin nombres, correo, dirección, precios persistidos, credenciales ni pagos.
- Hasta 50 productos y 1,000,000 unidades por línea; cantidades fraccionarias hasta tres decimales cuando corresponda. Subtotal estimado con aritmética entera BigInt, no una cotización vinculante.
- GET /v1/public/market/cart-items consulta exclusivamente identificadores validados y productos/perfiles publicados; precios y existencias recuperados del servidor. Retirados, falta de stock, unidad inválida y fallos de red se señalan sin crear pedidos ni reservas.
- Retorno permitido a /tienda después de login en ambos validadores de destino; no hay fusión del carrito invitado con el carrito de cuenta (R006).
- El módulo de navegador muestra advertencia si falla localStorage; no garantiza persistencia fuera del mismo navegador/origen, ni en navegación privada. Sin checkout ni pago en esta fase.

## Evidencia
Candidato backend: rama mita/guest-checkout-r003, HEAD 34cd0a789410741403110285af36cd171f2fca73. Base R002: 6962dcdb65275b44a4ad06a95e16423cf3e34094. Comparación: 7 commits, 5 archivos, 148 líneas agregadas, 9 eliminadas. Readback de cada escritura: exacto.
Módulo original publicable: mita/guest-cart-r003.js, commit f1fc1b707e7a7e9d90d7ffc47db99f518090dfc3; blob Git 44076632c9d53c4ae3023068c7e6d0d8a09c45f7, igualdad exacta con copia privada comprobada.
Pruebas del núcleo puro ejecutadas en V8 durante la generación: 16/16 PASS (vacío, JSON inválido, proyección de campos, IDs/cantidades inválidos, duplicados, límite, agregar/editar/quitar, decimales, máximo, producto retirado, stock, unidad, total entero, redondeo fraccional, precio inválido, persistencia serializada). La corrección posterior del paso fraccional modificó solo el adaptador DOM, no el núcleo probado.
Prueba de integración FastAPI escrita, no ejecutada. No hay prueba observada de navegador, login real, recarga real, concurrencia multiventana, ni CI Cero. No declarar PASS E2E.

## Residuos
- Ejecutar pruebas R002/R003 y suite de regresión con entorno autorizado; revisar manifest de release, límites de tráfico y recursos antes de despliegue. Validar restauración real tras login y carreras de escritura entre pestañas.
- Mostrar imágenes públicas con control de publicación; mantener el alcance actual CDMX.
- R004: checkout de invitado con validación de datos y autorización independiente; no activar pagos, reservas ni pedidos reales sin gates aplicables.
- Sin modificación de main, dominio público, base de producción o permisos.
