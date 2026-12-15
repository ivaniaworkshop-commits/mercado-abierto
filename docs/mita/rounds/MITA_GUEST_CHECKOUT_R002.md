# MITA · Guest Checkout · R002
Fecha: 2026-12-15
Estado: IMPLEMENTED_STAGING / READBACK_VERIFIED / TESTS_AUTHORED_NOT_RUN / NOT_DEPLOYED
Predecesor: R001, commit público c1885fa33d6f7a7f4c616aecf358516128b0dbd3.

## Delta funcional
- Nueva entrada /tienda sin sesión, con búsqueda, filtro por alcaldía, paginación, precios MXN y disponibilidad.
- Nuevo GET /v1/public/market/listings, de solo lectura, con catálogo de productos y perfiles publicados y proyección explícita de diez campos.
- El login permanece opcional para consultar el catálogo; las rutas privadas de administración, caja, pedidos y carrito autenticado conservan sus controles.
- Sin datos de contacto, identificadores internos de comercio, credenciales ni detalles financieros privados en la proyección pública. Sin pagos o pedidos nuevos.
- HTML generado en servidor con escape de datos y parámetros. No se agregan scripts de terceros.

## Evidencia de versión
Backend privado: rama candidata separada, commit final 6962dcdb65275b44a4ad06a95e16423cf3e34094. No se reproduce código privado en este repositorio público.
Comparación del candidato con su base: 2 archivos modificados, 111 líneas agregadas, 0 eliminadas; 62 de implementación y 49 de pruebas. Tres commits, incluyendo corrección del primer parche.
Readback exacto del contenido escrito: PASS. Verificación estructural: PASS; se preservó íntegramente el código base y se verificó una sola definición por ruta nueva. La discrepancia inicial de expansión de texto fue corregida antes del cierre de persistencia.
Pruebas escritas: dos casos de integración con escenarios de catálogo anónimo, proyección, paginación, retirada de publicaciones, escape HTML, validación y protección de rutas privadas. No se ejecutó pytest ni CI Cero en esta ronda: no existe recibo de ejecución. No equivale a prueba funcional aprobada.

## Residuos y próxima ronda
- Ejecutar pruebas completas de integración y regresión con entorno autorizado; revisar límites de tráfico y contenido publicado antes de exposición real.
- Incorporar imágenes públicas mediante una ruta con control de publicación, sin exponer imágenes privadas.
- Verificar el paquete/manifiesto de release y el despliegue candidato antes de alterar AMA.
- R003: carrito de invitado persistente, sin datos personales en el navegador y sin autorizar pedidos ni pagos.
- El botón AMA no se modificó y el dominio de producción sigue sin cambios. No promover este candidato hasta superar pruebas, revisión y autorización de publicación.
