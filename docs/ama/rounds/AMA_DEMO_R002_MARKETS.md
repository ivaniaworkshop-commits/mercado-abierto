# AMA · DEMO R002 — Tres mercados integradores
Fecha: 2026-12-15
Estado: LOCAL_DEMO_IMPLEMENTED / CHROMIUM_IN_MEMORY_PASS / PUBLIC_READBACK_PASS / NOT_DEPLOYED
Base: 7a606a0a7c993ada1ae2a0876312e1a4a2ec1edd (R001).
HTML autónomo: ama/demo/r002/index.html; commit 28a9b661127a82f17ea0d68834c1e07a93829bc5; blob Git 0c5a8817f49838278a4f503f3721792c9dc8159c; 37489 bytes locales, coincidencia exacta de blob y readback.

## Delta
Se separa Mercado colectivo de Mi espacio personal en los tres módulos. Deseo comprar: carritos públicos, historias, progreso y aporte sintético; privados excluidos. Deseo cotizar: solicitudes agregadas, estado, cantidad de ofertas, presentación de oferta de vendedor de prueba; aceptación de solicitud ajena bloqueada en el demo. Deseo vender: tiendas agregadas y catálogo colectivo, filtro por tienda y adición al carrito activo. Búsqueda, filtros y orden por nombre en los tres mercados. Nuevas publicaciones propias aparecen en su mercado sin duplicar fuente de datos. Se preservan editor multicarrito y mascota estática R015. Semilla inicial: tres deseos públicos, tres solicitudes, tres tiendas y seis productos. No se introducen perfiles comerciales adicionales.

## Evidencia ejecutada
14/14 PASS en Node VM con DOM/almacenamiento simulados sobre HTML local exacto: mercado por defecto, búsqueda, solicitudes públicas, separación de solicitudes propias, agregación/filtrado de tiendas, agregar al carrito, editor, privacidad de carrito, publicación con cuenta e historia, solicitud nueva, oferta y rechazo de adjudicación ajena, producto nuevo, persistencia de ejemplo y semilla idempotente.
Chromium instalado en contenedor, modo offline, HTML cargado mediante set_content. Recorrido escritorio: navegación tres mercados, búsqueda, separación espacio personal, filtro tienda, agregar artículo, crear/publicar carrito con cuenta, publicar solicitud y producto. 0 errores JS y 0 solicitudes externas observadas. Móvil 375 px sin desbordamiento horizontal en pantalla inicial. Capturas generadas de los tres mercados. No se acredita almacenamiento nativo tras recarga, URL pública, ni backend real.

## Residuos y decisiones propuestas
Nombres de mercados propuestos: Mercado de Deseos (comprar), Mercado de Necesidades (cotizar), Mercado de Productos (vender). R002 no implementa aún el índice de producción ni permisos reales: la sesión local es un interruptor de demo, los participantes son sintéticos. Faltan paginación, categorías, ubicación, ranking, moderación, proyecciones versionadas, historial, totalidad de guardas, beneficiario, conciliación y backend. El flujo de cotizaciones del vendedor de prueba es una simulación; no acredita separación de identidades ni autorización efectiva. No se modifican R001, main, producción ni pagos.