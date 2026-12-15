# MITA · R005A · Delta 01 — Gestión independiente de múltiples carritos
Fecha: 2026-12-15
Estado: REQUIREMENT_CONFIRMED / DESIGN_PROPOSED / NOT_DEPLOYED
Base: da2a2bcd23033725bdd8b7d15208bfc558f7c34e (R005A).

## Objetivo adicional del usuario
Una cuenta puede administrar múltiples carritos de manera separada. Cada carrito tiene su propia selección de productos y su propia visibilidad privada o pública (Mercado de Deseos). No se requiere crear otra cuenta, perfil comercial ni motor de carrito.

## Diseño candidato
- Panel Mis carritos: crear, nombrar, seleccionar carrito activo, abrir y editar cada carrito, consultar subtotal y estado, archivar o retirar según las obligaciones vigentes.
- Cada carrito tiene un identificador estable, titular, nombre, revisión y fechas; sus líneas se identifican por carrito y producto. Un mismo producto puede aparecer en varios carritos sin mezclar cantidades. Un carrito puede contener productos de múltiples vendedores.
- Privado por defecto, publicación voluntaria con historia obligatoria y beneficiario según R005A/R005. Cada publicación pública se vincula a un carrito y una revisión determinada; no publica los demás carritos.
- Separar visibilidad, financiación y ciclo de vida del pedido. Cada carrito tiene objetivos y saldos propios; aportaciones, pedidos y obligaciones no se trasladan automáticamente a otros carritos.
- Compra: cuenta y sesión obligatorias; conservar selecciones durante autenticación. La identidad del titular se deriva de la sesión, no de un identificador aportado por el cliente.
- Propuesta: permitir cambiar carrito activo al explorar, crear uno nuevo sin vaciar los anteriores y copiar selecciones explícitamente; copia crea carrito privado independiente, sin copiar aportaciones ni pedidos. Transferencia de artículos entre carritos sin financiación: operación explícita y atómica, no automática. Límites de recursos y política de carritos de invitado pendientes.
- Un carrito con aportaciones o pedidos no puede eliminarse ni cambiar objetivos de forma que invalide obligaciones; conciliar antes de cualquier cambio material. No almacenar datos privados en la proyección pública.

## Aceptación de implementación futura
1. Crear dos carritos en una cuenta y agregar el mismo producto con cantidades diferentes; modificar uno no modifica el otro.
2. Publicar solo uno con historia; el otro permanece invisible para visitantes y otras cuentas.
3. Cambiar carrito activo y conservar ambos tras recarga y autenticación.
4. Rechazar lectura y modificación de carritos privados ajenos incluso con ID conocido.
5. Comprar o contribuir a uno no altera selección, saldo ni estado de los demás.
6. Rechazar eliminación o traslado que vulnere aportaciones/pedidos; copia no clona obligaciones.
7. Probar concurrencia por revisión, aislamiento de titulares y protección de escrituras; registrar resultados reales.

## Alcance y siguiente ronda
Se incorpora este delta a R005B junto con separación de identidad del consumidor y privilegios de comercio. Las acciones detalladas son propuesta de diseño, no funcionalidades ejecutadas. No se modifica aplicación, main, producción, datos, permisos ni pagos. No hay pruebas funcionales ejecutadas en esta ronda documental.
