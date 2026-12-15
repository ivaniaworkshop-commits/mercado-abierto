# MITA · R005 — Perfiles comerciales y Deseo público
Fecha: 2026-12-15
Estado: PRODUCT_REQUIREMENTS_CONFIRMED / DESIGN_ONLY / NOT_DEPLOYED
Predecesor: R004C, commit 3304cd15fb1e7e6b2ad8210a59135251511f6006.

## Requisitos confirmados por el usuario
Tres perfiles: Comprador (base), Solicitante de cotización y Vendedor. Cuatro modalidades: Deseo comprar, Deseo, Deseo cotizar y Deseo vender. Una identidad puede ejercer capacidades de varios perfiles; cualquier perfil puede publicar un Deseo. Explorar y preparar carrito no requiere registro; comprar sí requiere cuenta y sesión conforme a R004C.
- Deseo comprar: seleccionar productos de los vendedores y formar carrito.
- Deseo: hacer público un carrito elegido, incluyendo una pequeña historia de por qué se desean los productos. Cualquier persona puede contribuir a una fracción o a la totalidad de uno o varios productos para el beneficiario elegido, con los requisitos de cuenta y pago aplicables.
- Deseo cotizar: publicar una necesidad, recibir cotizaciones de proveedores interesados, comparar, aceptar una oferta y seguir el workflow de provisión.
- Deseo vender: tienda clásica y gestión de productos, inventario, ventas y respuesta a cotizaciones.

## Contrato de diseño propuesto: Deseo
La historia obligatoria pertenece a la entidad Deseo (publicación del carrito), no al producto del vendedor. Se permite una nota opcional por artículo. Mantener carrito privado y publicación pública como entidades distintas; publicar requiere una acción explícita del titular. Propuesta: título, historia, beneficiario (representación pública sin datos sensibles), líneas de producto y cantidades, importe objetivo, saldo confirmado y pendiente, estado de publicación y fecha. La historia debe ser breve, no vacía y explicar el motivo; longitud exacta y política editorial pendientes de decisión. Guardar la historia como texto plano y escapar al mostrar.
Propuesta de permisos: cualquier usuario registrado puede crear/publicar su propio Deseo, sin adquirir privilegios de vendedor; cualquier visitante puede explorar deseos públicos; para aportar económicamente se aplica registro obligatorio y los requisitos del proveedor de pago. No publicar dirección, teléfono, correo, datos de pago, identificadores privados ni información que identifique a terceros sin autorización; moderación, reporte y retirada de contenido antes de exposición pública. No exigir historias de sufrimiento ni documentos personales para publicar.
Propuesta de estados: BORRADOR → PUBLICADO → FINANCIADO_PARCIAL → FINANCIADO_TOTAL → PEDIDO → ENTREGADO, con pausa/cancelación y tratamiento de devoluciones. Estado financiero y estado de entrega son dimensiones independientes; solo evidencia autorizada de pago modifica saldo confirmado. Precio, inventario, envío, contribuciones simultáneas, excedentes, cancelaciones y reembolsos requieren contrato transaccional y verificación. No activar pagos o publicar datos reales en esta ronda.

## Reconciliación del programa
R004C sigue vigente para registro obligatorio al comprar. R005 se amplía a arquitectura comercial confirmada. Próximo candidato R005A: separar identidad del consumidor de membresías/privilegios comerciales; modelar autorización acumulable y Deseo privado/publicado con historia obligatoria. Después: cotización abierta, contribuciones y seguimiento por cuenta; integrar carrito y ejecutar pruebas E2E antes de promoción. El laboratorio R004B queda histórico y no autoriza compras anónimas. No se modifican backend, main, producción, permisos, inventario ni pagos. No se ejecutan pruebas funcionales en este registro de requisitos.
