# MITA · Guest Checkout · R004B
Fecha: 2026-12-15
Estado: LAB_IMPLEMENTED / LOCAL_TEST_PASS / PUBLIC_READBACK_VERIFIED / BACKEND_INTEGRATION_HOLD / NOT_DEPLOYED
Predecesor público R004: 167c805c92d07036049b558a444c9207824975bc. Backend candidato R004: c72c3c124f7420924d3fe1df2546c96789b83303. Ambos HEAD verificados antes de la ronda.

## Delta ejecutado
Laboratorio SQLite aislado, sin conectar a la base comercial. Identidad de invitado independiente de cuentas comerciales, prueba aleatoria de 256 bits almacenada mediante SHA-256 (no en claro). Pedido de laboratorio con líneas y clave idempotente por invitado, recálculo de subtotal en centavos, validación de disponibilidad y unidad, reserva y escritura atómicas con rollback. Rechaza precio cambiado, productos no publicados, cantidades inválidas, duplicados y reutilización de clave con contenido distinto. Un reintento idéntico devuelve el mismo pedido sin descontar stock nuevamente. Sin cuentas comerciales ficticias, PII, pagos, envío ni acceso de red.

## Evidencia reproducible
- mita/guest_order_r004b.py: commit de incorporación de6cc16dd2f46472da3a12dfdee19b6fe06950d4; blob Git 7e532c40c9423e5bdbecd402d9d850eef61ec00b; SHA-256 16ababa09a896c920b56858d72b1bb30e9a7341b0fc80776de1bf05b5a91144f.
- mita/test_guest_order_r004b.py: commit a372c5309e8b4071eefff15058c370548c86daa7; blob Git 02d7bb1cf662512bca05c09b6905fda65dcf8357; SHA-256 c337ee401969b4127e2e13ed206c3717a78d1aaa55831351aad42e27e14e95e1.
- Local: python -m unittest -v, 14/14 PASS; 0.231 s observados en una ejecución. SQLite temporal por prueba.
- Casos: reserva, replay, conflicto idempotente, aislamiento de invitados, invitado desconocido, rollback por precio, rollback multilínea, duplicado, cantidad booleana, unidad fraccionaria inválida, retirada, concurrencia por última unidad, prueba no almacenada en claro, rechazo de campos extra.
- Concurrencia: dos conexiones y dos invitados disputaron una unidad; una reserva aceptada, otra STOCK, inventario final cero, exactamente un pedido.
- Readback de los dos archivos: contenido exacto e igualdad de blobs Git frente a archivos probados localmente, PASS.

## Contraste y deuda
SQLite serializa escritores mediante BEGIN IMMEDIATE; no demuestra comportamiento PostgreSQL ni transacciones distribuidas. El prototipo es laboratorio, no endpoint de aplicación. No existe caducidad/liberación de reservas, sesión revocable, validación de domicilio/contacto, consentimiento, envío, total final, ni autorización de pagos. El subtotal solo detecta cambios de importe agregado, no cambios compensados por línea. Antes de producción se requiere vincular revisión a precios y versiones por línea y destino, control de tráfico, prueba de idempotencia concurrente en PostgreSQL, migraciones, reserva temporal y cancelación, aislamiento de datos, integraciones R002–R004 y CI Cero. R005 puede construir seguimiento en laboratorio con credencial de alcance limitado independiente de la sesión; no puede declarar seguimiento real de pedidos de producción.
No se modifica el backend privado, main, despliegue ni inventario real en esta ronda. Estado global V115 FAIL_CLOSED sin cambio.
