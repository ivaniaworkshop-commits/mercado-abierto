# AMA · DEMO R003 — Tres mercados independientes
Fecha: 2026-12-15
Estado: IMPLEMENTED_LOCAL / CHROMIUM_IN_MEMORY_PASS / READBACK_PASS / NOT_DEPLOYED
Base R002: bd8dac0fc0c3a8cdeef9e7c89fb23cab6ed750d0.
HTML: ama/demo/r003/index.html, commit e92d20d6343c0ec49db1f5edd54865ba212ceca9, blob 2fa2a7691a546f4d6b972c2778b9b6bdfc918aa3, 38685 bytes.

## Requisito corregido
No existe un mercado general que contenga tres filtros. AMA integra tres mercados públicos distintos, cada uno con destino, colección, búsqueda, filtros y estado de navegación propios; reutiliza infraestructura y componentes sin mezclar sus colecciones. Cada mercado tiene un enlace a su espacio personal.
- Mercado Deseo comprar: #mercado/deseo-comprar; carritos públicos, historias y progreso. Espacio propio: #mi-espacio/deseo-comprar.
- Mercado Deseo vender: #mercado/deseo-vender; productos y tiendas. Espacio propio: #mi-espacio/deseo-vender.
- Mercado Deseo cotizar: #mercado/deseo-cotizar; solicitudes públicas y ofertas. Espacio propio: #mi-espacio/deseo-cotizar.
Se retira el selector genérico «Mercado colectivo» de la interfaz. Se preserva mascota vectorial R015 y editor de R002. Las rutas hash son elección técnica del demo autónomo, no rutas de producción.

## Evidencia
Chromium local, offline, HTML exacto cargado mediante set_content: 27/27 PASS. Destinos independientes, colecciones correctas, búsqueda y filtros propios conservados al navegar, tres rutas personales, exclusión de solicitudes ajenas del espacio personal, acceso directo por hash, retorno de ruta desconocida, cero errores JS y cero solicitudes externas observadas, ancho móvil 375 px en los tres mercados. Navegación file:// bloqueada por política del entorno; apertura de archivo local directo no verificada. Identidad local/GitHub verificada por blob. No backend, almacenamiento real compartido, cuentas reales, pagos, promoción ni modificación de main.
