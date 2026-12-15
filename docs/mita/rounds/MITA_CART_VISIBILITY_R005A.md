# MITA · R005A — Visibilidad del carrito y Mercado de Deseos
Fecha: 2026-12-15
Estado: REQUIREMENT_CONFIRMED / DESIGN_ONLY / NOT_DEPLOYED
Predecesor: R005, commit 86bec2211cc97951e6ffa52f74a98bd942abea6f.

## Decisión del usuario
Un carrito puede ser privado o hacerse público. Privado es el carrito normal de compra; público entra en el Mercado de Deseos. Un mismo motor de carritos, no dos módulos de compra ni perfiles adicionales. Deseo es una modalidad de publicación y financiación del carrito de cualquier perfil.

Tres perfiles/capacidades comerciales: Comprador (base), Solicitante de cotización, Vendedor. Tres módulos principales: Deseo comprar (incluye carritos privados y Mercado de Deseos), Deseo cotizar y Deseo vender. Se conserva la distinción semántica entre compra individual y colaborativa.

## Comportamiento requerido
- PRIVADO por defecto: solo su titular autorizado lo consulta y modifica; para visitantes, selección local sin cuenta. Nunca aparece en listados públicos.
- PUBLICACIÓN voluntaria: elegir carrito, escribir una historia breve obligatoria que explique el motivo y autorizar explícitamente su publicación. No modificar la ficha de producto del vendedor.
- PÚBLICO: aparece en el Mercado de Deseos; otras personas pueden explorar y contribuir a una fracción o totalidad, por artículo o carrito, para el beneficiario previsto. La contribución efectiva queda sujeta al registro y autorización de pago vigentes.
- Mantener el registro obligatorio para comprar; publicar requiere cuenta. No convertir automáticamente carritos privados en públicos.
- Preservar privacidad del beneficiario y titular; no publicar domicilio, datos de contacto privados, credenciales o datos de pago.

## Diseño propuesto
CART es el agregado de selección; WISH_PUBLICATION es una proyección pública explícita y versionada del carrito, no un segundo motor de carrito. Visibilidad, financiación y estado del pedido se modelan por separado. Permitir retirar publicación del mercado sin destruir historial de aportaciones ni pedidos. Antes de editar objetivos financiados o retirar un deseo con aportaciones, conciliar saldos y obligaciones; no borrar ni transferir fondos automáticamente. Definir política de sincronización de versiones, caducidad, cambios de precio, inventario y aportaciones antes de implementación transaccional.

## Reconciliación
Se precisa R005: cuatro experiencias visibles pueden organizarse en tres módulos; Deseo no constituye perfil ni motor de carrito independiente. R004C permanece vigente. R005A es únicamente la aclaración documental; la siguiente subronda R005B implementará separación de identidad de comprador y privilegios comerciales, y modelo de visibilidad con pruebas de autorización. No se modifican aplicación, main, producción, permisos, datos reales ni pagos; no se ejecutan pruebas funcionales.
