# MITA · Guest Checkout · R004
Fecha: 2026-12-15
Estado: REVIEW_IMPLEMENTED_STAGING / CORE_TESTED_LOCAL / READBACK_VERIFIED / ORDER_EXECUTION_HOLD / NOT_DEPLOYED
Predecesor público R003: c91bafbcc243c045ad13b4ae10b838d5b39b9197.

## Delta
- En /tienda: revisión como invitado, iniciar sesión o crear cuenta; las opciones de cuenta regresan a la tienda cuando la autenticación existente lo permite. No se modifica el permiso de registro.
- Formulario preliminar de entrega: alcaldía y código postal de cinco dígitos; no se guardan en localStorage ni se solicitan datos de contacto/domicilio completo hasta disponer de un flujo autorizado.
- POST /v1/public/market/checkout-review es cálculo de solo lectura: esquema estricto, máximo 50 líneas, sin precios aportados por cliente, sin duplicados, verifica catálogo publicado, unidad, cantidad, existencias y subtotal en centavos.
- Redondeo por línea half-up, límite de subtotal 100,000,000 centavos. Entrega y total definitivo nulos hasta cotizar. La validación postal es sintáctica, no geográfica.
- El cliente invalida la revisión al editar datos o carrito y descarta respuestas obsoletas. No crea pedidos, no reserva inventario, no concede identidad ni autoriza pagos. Los flags checkout_available/order_created/stock_reserved/payment_authorized son falsos.

## Evidencia
Backend candidato: rama mita/guest-checkout-r004, commit c72c3c124f7420924d3fe1df2546c96789b83303; base R003 34cd0a789410741403110285af36cd171f2fca73. 6 commits, 5 archivos, 192 líneas añadidas y 3 eliminadas. Readback exacto de cada escritura.
Núcleo público mita/guest_review_r004.py: blob 9623cbaf4b808a41a7e3f658acac933b2bd421d8; SHA-256 b637736669a8c0c354e0f40a166cd4bbb9ff69bcea84f33515c3f4ac75e57a44. Coincidencia del blob local probado con las dos copias de GitHub: PASS.
Python local: 16/16 comprobaciones PASS sobre ese núcleo (subtotal, ausencia de pago/pedido, envío desconocido, carrito vacío, duplicados, ID inválido, cero, booleanos, unidad, stock, retirada, redondeo cero, límite, precio inválido, número de líneas, cantidad máxima). Script reproducible con los mismos casos en mita/test_guest_review_r004.py; el script publicado es una reorganización de las comprobaciones ejecutadas, no una ejecución remota.
Adaptador público mita/checkout-r004.js: blob 91285728bc756e7bb97eca742de2b2190fc7fb5c, readback exacto en ambos repositorios. Prueba de integración FastAPI escrita, no ejecutada. No hay evidencia de navegador real ni CI Cero.

## Residuos y dependencia de R005
R004 no equivale a guest checkout transaccional completo. Faltan: modelo de identidad/pedido invitado separado de cuentas comerciales, consentimiento y contacto mínimo, dirección y entrega validadas, cálculo definitivo, idempotencia, reserva/stock transaccional, autorización de pagos, control de tráfico, migraciones y pruebas E2E. No insertar compradores ficticios ni reutilizar identidades existentes.
R005 seguimiento seguro depende de un pedido invitado verificable. Priorizar subronda R004B (contrato e implementación de pedido candidato con pruebas sintéticas y gates explícitos) antes de activar seguimiento o cobros. No publicar cambios en main, producción ni modificar permisos sin superar gates.
