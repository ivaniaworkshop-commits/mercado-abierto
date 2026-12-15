# MITA · Guest Checkout · R001
Fecha: 2026-12-15
Estado: DESIGN_APPROVED / IMPLEMENTATION_PENDING / NOT_DEPLOYED
Base pública: ac6fc896e072aae2d86439c88d10fa06a2655288

## Decisión de producto
Primero mostramos el valor del mercado. Solicitamos identificación únicamente cuando la operación lo necesita.
AMA → Entrar a MITA → Mercado público → búsqueda, filtros y productos → carrito → finalizar compra → invitado / iniciar sesión / crear cuenta → entrega → revisión → pago autorizado → confirmación → seguimiento seguro. Crear una cuenta es opcional para el comprador cuando las condiciones de la operación lo permiten.

## Acceso
| Función | Invitado | Cuenta registrada |
| --- | --- | --- |
| Explorar, buscar, consultar productos, precios y existencias publicados | Sí | Sí |
| Carrito | Sí | Sí |
| Compra | Condicionada a validación y autorización | Condicionada a validación y autorización |
| Seguimiento de pedido propio | Enlace seguro | Sesión y autorización |
| Guardar direcciones | No | Sí |
| Publicar, administrar negocio, caja y cobros | No | Según permisos |

## Implementación incremental
- R002: catálogo público de solo lectura, únicamente productos y perfiles autorizados para publicación; proyección explícita de campos públicos, paginación y pruebas negativas.
- R003: búsqueda y carrito invitado persistente; no guardar información personal ni secretos en almacenamiento del navegador; precios y existencias se recalculan en servidor.
- R004: checkout con registro opcional, validación de entrega, consentimiento, identidad mínima cuando proceda, idempotencia y autorización de pago independiente.
- R005: seguimiento seguro de pedidos propios mediante credencial aleatoria de alcance limitado, revocable y con expiración; no usar identificadores de pedido como autenticación.
- R006: integración de cuentas existentes y carrito, sin duplicar pedidos, sin ampliar permisos.
- R007: CI Cero, pruebas E2E, regresión de permisos, revisión y publicación autorizada; comprobación HTTP de la entrada AMA → MITA.

Los identificadores de rondas anteriores son propuesta de secuencia para este módulo, no versiones globales ni resultados ejecutados.

## Guardas y aceptación
Separar tienda pública de panel privado. No desactivar autenticación global, autorización por recurso, CSRF, aislamiento de negocios ni controles de pago. No publicar datos personales, credenciales, datos financieros internos ni código privado sin revisión y autorización. No confirmar cobros por una acción de interfaz. Los pedidos, pagos reales y despliegues permanecen sujetos a autorización y verificación.

R001 entrega únicamente este contrato de diseño. Criterios futuros: visitante puede explorar y usar carrito sin cuenta; datos privados y escrituras administrativas permanecen inaccesibles; checkout verifica valores del servidor; las tres rutas de acceso mantienen el carrito; no hay pedidos duplicados; seguimiento solo del pedido autorizado; pruebas positivas y negativas; navegación real desde AMA.

## Registro obligatorio por ronda
Antes de escribir: recuperar HEAD, identificar delta, revisar visibilidad y datos publicables. Por cada ronda material: código o documentación pública autorizada, archivos modificados, pruebas ejecutadas y sus resultados reales, riesgos, residuos, estado de despliegue, commit SHA y readback de contenido. Conservar historial por ronda y enlaces a commits. Si una parte pertenece al backend privado, registrar solo resumen publicable y evidencia no sensible, no copiar el código privado. La etiqueta de diseño, implementación, prueba y despliegue se mantiene separada. No declarar PASS sin evidencia, ni crear rondas vacías.

Siguiente: R002, catálogo público. En R001 no se ha modificado la aplicación ni el dominio de producción, no se han ejecutado pruebas funcionales ni habilitado pagos.
