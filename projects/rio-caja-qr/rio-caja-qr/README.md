# RÍO Caja QR (DEMO) · DEV-CAJA-01 · plugin WooCommerce local

Método de pago de **demostración** para WooCommerce. El pedido queda **pendiente** con un intento de cobro cuyo importe sale del servidor, en centavos MXN exactos. **No cobra, no genera QR bancario y no se conecta a ningún proveedor.** Viene desactivado.

- **Autor:** Claude.
- **Integración:** candidato de fuentes editables para revisión.
- **límites de la demostración:** sin pagos reales, despliegue, merge a main ni credenciales.

## Archivos

| Ruta | Qué es |
|---|---|
| `rio-caja-qr.php` | Cabecera del plugin. Solo carga las clases si existe `WC_Payment_Gateway` y registra el método |
| `includes/class-rio-caja-intents.php` | Dominio puro: `Rio_Caja_Money` (importes exactos) y `Rio_Caja_Intents` (intentos, idempotencia, expiración y estados) |
| `includes/class-rio-caja-gateway.php` | `Rio_Caja_Gateway extends WC_Payment_Gateway`: ajustes, disponibilidad, `process_payment` y página de pedido recibido |
| `includes/class-rio-caja-fixture.php` | Proveedor de demostración no pagable, proveedor vivo **deshabilitado** y harness de confirmación ficticia |
| `tests/bootstrap.php` | Stubs mínimos de WordPress y WooCommerce. **No son WordPress real** |
| `tests/run-tests.php` | 19 casos sin PHPUnit; sale con código 1 si algo falla |

Todo usa el prefijo `Rio_Caja_` / `rio_caja_` y el text domain `rio-caja-qr`. No comparte archivos ni estado con RÍO Deseos.

## Comportamiento

| Aspecto | Comportamiento |
|---|---|
| **Disponibilidad** | Solo con las cuatro condiciones a la vez: `enabled = yes` (por defecto `no`), la casilla "Entiendo que es DEMOSTRACIÓN" marcada (por defecto `no`), tienda en MXN y entorno distinto de `production` según `wp_get_environment_type()` |
| **Importe** | Se toma de `$order->get_total('edit')` y se convierte a centavos **como texto**: más de 2 decimales, notación científica, negativos o comas se rechazan, sin redondeo. Un float se pasa por `json_encode` (la representación más corta) y se valida como texto: `0.1 + 0.2` se rechaza |
| **Intento** | Se guarda en la meta del pedido `_rio_caja_intent` (JSON) con la API de `WC_Order`. Lleva `id` (`rcq_` + 32 hex), `order_id`, `amount_minor`, `currency`, `state`, `created_at`, `expires_at`, `version`, `events` (hashes SHA-256) e `history`. **No guarda datos del cliente** |
| **Idempotencia** | Reintentar el pago devuelve el **mismo** intento mientras siga pendiente, vigente y con el mismo importe. Si el importe cambió, el intento anterior pasa a `SUPERSEDED` y se crea otro. Si venció, pasa a `EXPIRED` y se crea otro. Si estaba confirmado, no se reemplaza |
| **Vigencia** | Por defecto 900 s; se acota a 360–3600. El mínimo es una restricción de esta demostración |
| **Estados** | `PENDING` → `CONFIRMED_FIXTURE` · `EXPIRED` · `SUPERSEDED` |
| **Pedido** | Se queda en **pendiente**. El plugin nunca llama al cierre de pago de WooCommerce ni cambia el pedido a "procesando" o "completado" |
| **Página "pedido recibido"** | Muestra "DEMOSTRACION - NO PAGABLE", el intento, el importe, el estado y la vigencia, todo con `esc_html`. Sin QR, sin enlaces y sin datos del cliente |

### Confirmación ficticia (solo para pruebas)

`Rio_Caja_Fixture::confirm()` **no está conectada a ningún hook, ruta REST, AJAX ni webhook**. Para que funcione se necesitan las dos cosas:

1. `define( 'RIO_CAJA_FIXTURE_HARNESS', true );`
2. Entorno `local` o `development`.

Además valida, en este orden:

1. Formato del evento.
2. Que el intento pertenezca a **ese** pedido (intentos de pedidos ajenos y meta copiada se rechazan).
3. Replay: el mismo evento no produce efectos y se reporta como duplicado.
4. Estado del intento.
5. Expiración.
6. Moneda.
7. Importe exacto en centavos (`int`).
8. Que el pedido no haya cambiado desde que se emitió el intento.

Si todo pasa, el intento queda en `CONFIRMED_FIXTURE` y se añade una nota "FICTICIA". El pedido **no** se marca como pagado.

## Pruebas (resultado real en el laboratorio original: PHP 8.3.6 CLI, sin red)

```bash
cd rio-caja-qr
for f in rio-caja-qr.php includes/*.php tests/*.php; do php -l "$f"; done   # sintaxis
php tests/run-tests.php                                                      # unitarias con stubs
```

| Nivel | Estado |
|---|---|
| `php -l` (6 archivos) | **PASS** |
| Unitarias con stubs WP/WC (19 casos) | **19/19 PASS** |
| Instalación en WordPress + WooCommerce real | **NOT_RUN**: no hay WP/WC ni red en el entorno |
| Checkout clásico E2E / Checkout Blocks / HPOS | **NOT_RUN** |

| # | Caso | Resultado |
|---|---|---|
| 00 | Harness deshabilitado sin la constante | PASS |
| 01 | Sin webhooks, REST, AJAX ni endpoints públicos | PASS |
| 02 | Método deshabilitado por defecto y solo DEMO fuera de producción | PASS |
| 03 | Estado pendiente, centavos y sin cobro | PASS |
| 04 | Idempotencia de creación | PASS |
| 05 | Importes exactos sin floats | PASS |
| 06 | Monto alterado | PASS |
| 07 | Moneda | PASS |
| 08 | Pedido ajeno | PASS |
| 09 | Replay | PASS |
| 10 | Conflicto (segundo evento, pedido modificado, intento reemplazado) | PASS |
| 11 | Expiración | PASS |
| 12 | Harness solo en local/development | PASS |
| 13 | Nunca marca pagado | PASS |
| 14 | Protección de datos | PASS |
| 15 | Página escapada y no pagable | PASS |
| 16 | Meta dañada falla cerrado | PASS |
| 17 | Generador de ID defectuoso | PASS |
| 18 | Estático: sin red, webhooks, cobro ni compatibilidad declarada | PASS |

**Control de mutación.** Siete defectos introducidos a propósito hacen fallar al menos una prueba cada uno:

- no validar el importe;
- quitar el antirreplay;
- no ligar el intento al pedido;
- habilitar el harness en producción;
- activar el método por defecto;
- calcular el importe con floats;
- quitar la expiración.

Al restaurar el original, todo vuelve a 19/19.

## Instalación en un sandbox aislado (no ejecutada aquí)

1. Usar un WordPress **local y desechable** (por ejemplo wp-env, LocalWP o un contenedor) con WooCommerce, **sin datos reales**, sin pasarelas vivas y con `WP_ENVIRONMENT_TYPE` en `local`.
2. Copiar la carpeta `rio-caja-qr/` a `wp-content/plugins/` y activar el plugin.
3. En WooCommerce → Ajustes → General, moneda **MXN**.
4. En WooCommerce → Ajustes → Pagos → "RÍO Caja QR (DEMO)", marcar **Activar** y **Reconocimiento**.
5. Probar con el **checkout clásico** (shortcode `[woocommerce_checkout]`). El método **no aparece en Checkout Blocks** porque no registra una integración de Blocks.
6. Para confirmar de forma ficticia, desde un script WP-CLI de prueba (nunca desde una URL):

   ```php
   define( 'RIO_CAJA_FIXTURE_HARNESS', true );
   $order = wc_get_order( 123 );
   $i = json_decode( $order->get_meta( '_rio_caja_intent' ), true );
   Rio_Caja_Fixture::confirm( new Rio_Caja_Intents(), $order, $i['id'], $i['amount_minor'], 'MXN', 'evt_prueba_0001' );
   ```

7. **Retirada:** desactivar y borrar el plugin. La meta `_rio_caja_intent` se queda en los pedidos de prueba; el sandbox es desechable.

## Compatibilidad: no declarada

- **HPOS:** el código solo usa la API de `WC_Order` (`get_meta`, `update_meta_data`, `save`) y no usa SQL ni post meta directos, así que *debería* funcionar con HPOS. Aun así, **no se declara compatibilidad** con `FeaturesUtil::declare_compatibility` porque no se probó en un WooCommerce real. Hay que declararla solo después de probarla con HPOS activado y con el modo de sincronización.
- **Checkout Blocks:** no está soportado. Haría falta una integración `AbstractPaymentMethodType` y probarla.
- **Concurrencia:** WordPress no ofrece bloqueos de fila por la API de pedidos. Dos solicitudes simultáneas pueden crear dos intentos; gana la última escritura, y la confirmación solo acepta el intento vigente. Para garantías transaccionales hace falta persistencia propia (integración futura).

## Proveedor vivo

No implementado. El adaptador devuelve `LIVE_DISABLED`; no incluye código de red ni configuración de credenciales. Las pruebas del proveedor y la revisión de sus contratos están fuera del alcance de esta demostración.

## Limitaciones frente al bounty

- El requisito reportado de **un QR CoDi generado por pey NO se cumple**: aquí solo hay un texto de demostración no pagable. Cumplirlo exige una cuenta y credenciales de comercio pey, una ruta segura de secretos y autorización específica. Por eso queda en **HOLD** y no se sustituye por una imagen.
- No se verificó en WooCommerce real ni con pedidos de prueba reales; no hay evidencia E2E.
- Las bases oficiales del concurso, su alcance y la elegibilidad no se revisaron en esta tarea.
- **Estado:** `READY_LOCAL`. **No** es `INTEGRATED_SANDBOX`, ni `REAL_VERIFIED`, ni `SUBMITTED`.

## Nota de alcance

Resultados anteriores reportados por el autor original; no equivalen a nueva ejecución o aceptación. Evidencia posterior parcial: Liquid con stubs y navegador local para Deseos; WordPress local sin WooCommerce para Caja QR. No se verificó tienda nativa ni pago. Documentación saneada; lógica y pruebas preservadas.
