# MITA · R004C — Cuenta obligatoria para comprar
Fecha: 2026-12-15
Estado: REQUIREMENT_SUPERSEDED / IMPLEMENTED_STAGING / READBACK_VERIFIED / INTEGRATION_TEST_PENDING / NOT_DEPLOYED

## Decisión del usuario
El registro y login son opcionales para explorar, buscar, ver productos y preparar el carrito. Para comprar se exige una cuenta registrada y una sesión válida, conforme a la política vigente de identidad. Si ya dispone de cuenta, inicia sesión; no se obliga a crear una segunda cuenta.

Flujo vigente: AMA → MITA → catálogo público → carrito → finalizar compra → crear cuenta o iniciar sesión → regresar a la tienda conservando el carrito local → revisión de compra autenticada → entrega, pedido y pago cuando sus gates estén acreditados → seguimiento autenticado del pedido propio.

## Supersesión
- R001: se supersede la opción de compra sin cuenta.
- R002 y R003: se conservan catálogo público y carrito local anónimo.
- R004: se conserva el motor de cálculo de revisión, pero se elimina su ruta anónima y se exige sesión en POST /v1/market/checkout-review.
- R004B: el laboratorio de pedidos anónimos se conserva como evidencia histórica y aprendizaje de atomicidad/idempotencia. No es candidato de integración para compras anónimas.
- R005: seguimiento de pedidos propios mediante cuenta autenticada y autorización por recurso; no emitir credenciales de seguimiento anónimo.
- R006: conservar e integrar carrito con cuenta existente, sin duplicar pedidos ni otorgar privilegios.
- R007: pruebas CI Cero, E2E y publicación autorizada.

## Ejecución de la corrección
Backend candidato: rama mita/account-required-r004c; base c72c3c124f7420924d3fe1df2546c96789b83303; HEAD a2c21e09bb7d9441d0844b76678756b47dc234e5. Tres commits, tres archivos, 46 líneas añadidas y 27 eliminadas. Readback exacto de cada escritura.
La página /tienda permanece pública; sin sesión muestra Crear cuenta para comprar y Ya tengo cuenta · Iniciar sesión. Con sesión válida muestra el formulario de revisión. El adaptador envía credenciales del mismo origen y maneja sesión caducada. La revisión continúa sin efectos de pedido, reserva o pago.
Copia pública versionada mita/checkout-r004c.js: blob 66daac08128b05dbb04154e114645286b25f5fba, igual al adaptador privado por readback.
Se sustituyó la prueba de revisión anónima por una prueba de sesión obligatoria, eliminación de ruta anterior, permisos y ausencia de efectos transaccionales. Prueba de integración escrita, no ejecutada. No se modificó la política de identidad, la base real, main ni producción.

## Pendientes
Validar registro, retorno y conservación de carrito en navegador real, incluida política de verificación vigente y disponibilidad de registro. Acreditar que el comprador puede registrarse como consumidor sin requerir privilegios comerciales, y autorización del pedido propio. Mantener pagos y pedidos nuevos deshabilitados hasta la verificación y autorización de publicación.
