# AMA · R006 · OMNIREADBACK02 e instrucciones pendientes
Fecha: 2026-12-15
Estado: AUDIT_EXECUTED / READBACK_PASS / IMPLEMENTATION_INCOMPLETE / NOT_DEPLOYED
Base de auditoría: 3f35d91068e566a1a87bf94d4843bba9923bed37; rama idéntica al recuperar.
Código: ama/demo/r006/index.html; blob 292ed59c48a3ccb848a2f7b3c1e1a9003dc324c0; SHA-256 local recalculado 6bb885b1a43c1c8ad6dab6aa2fd8847a87a8550ffd4131942e23aef99528effd, coincide con registro R006. Árbol R006.DELTA01: 103 nodos, 46 transiciones, 26 guardas.
Matriz reconciliada: ama/audit/AMA_R006_READBACK_COVERAGE.json, commit fa4b59a4b8ac35dbecda720157dd95eacfe22f44; readback exacto.

## Cobertura
R004: 33 básicos, 33 parciales, 36 ausentes (102 nodos).
R006: 44 básicos, 36 parciales, 23 ausentes (103 nodos). 21 registros de delta revisados; 16 cambian clasificación incluyendo SELL.MARKET nuevo. Editor: R004 12/6/12; R006 20/10/0. La clasificación de nodos sin delta material se conserva de R004; no se declara una prueba individual nueva para cada nodo. Los diez nodos de editor parciales son presupuesto, orden, reprecificación, fusión, visibilidad/publicación, retiro/privacidad, beneficiario, publicación, revisión y guardado. El avance por conteo de nodos no representa avance de esfuerzo ni producción.

## Reejecución y adversarial
Se ejecutaron nuevamente los runners locales R006 y regresión sobre el HTML exacto: 30/30 y 43/43 PASS, cero errores JS y solicitudes externas en ambos. Chromium offline con set_content y almacenamiento simulado. Adicionalmente, cinco escenarios adversariales reproducidos:
- A01: objetivo privado no guardado se pierde al alternar mercados.
- A02: cantidad solicitada 2, stock 1, cero incidencias.
- A03: deseo público con cantidad 8, stock 2; aporte sintético aumentó de 17000 a 17100 centavos. Nueva guarda de elegibilidad debe impedirlo.
- A04: presupuesto 0.001 MXN se almacena como 0 centavos con aviso de éxito.
- A05: deseo con 100 centavos financiados permanece público al intentar retirarlo. Es una brecha de cancelación/conciliación, no una razón para suprimir la protección de fondos.
Cuatro defectos y una brecha de flujo; no se corrigieron en auditoría. Casos de stock obtenidos por modificación controlada del catálogo sintético, no proveedor real. No se publicaron runners locales en esta ronda. No CI Cero global, no autenticación efectiva, no prueba de persistencia nativa ni concurrencia.

## Instrucciones y cola
CONFIRMADAS: tres mercados independientes y tres espacios personales; AMA única marca; multicarrito privado por defecto, historia y publicación expresa; compra requiere cuenta; reprecificar preservando aportes; agotado se retira y solicita decisión; retirar QR al registrar confirmación verificable; ofrecer reasignación de excedentes a otro producto de forma consentida y contractualmente admitida; mascota y paleta anteriores; sandbox y persistencia pública por ronda. Reprecio y agotado a cero demostrados en casos locales; faltante positivo sigue abierto. Cierre QR y reasignación no implementados, tampoco se acreditan capacidades del proveedor. Autorización efectiva pendiente. Marca estática presente, 10 GIF históricos y 96 conductas no integrados.
P0 R007: detectar faltante parcial (stock positivo insuficiente), pausar/revisar destino afectado, no nuevos aportes sobre selección inviable; conservar historial y fondos. Diseñar y probar retiro/cancelación financiada como suspensión de aportes más conciliación sin efectos financieros reales. Aceptar sustitución o ajuste de cantidad solo explícitamente. Corregir A01 y A04; reejecutar 73 casos y cinco adversariales.
P1: cerrar editor parcial (categoría, fusión segura, revisión y borradores, proyección versionada, moderación, beneficiario), separar intención/entrada pública de acción autenticada en CART.CHECKOUT y WISH.CONTRIBUTE. Definir invariantes de stock y dinero, no elevar privilegios ni copiar obligaciones.
P2: mapa logístico multivendedor, cotizaciones estructuradas y comparación por conjunto/línea, precios, entrega, costo y vigencia; evaluar alternativas en sandbox con datos sintéticos. Modelo de QR no cobrable, confirmaciones ficticias, movimiento idempotente, excedente, consentimiento y conciliación; ofrecer devolución por canal autorizado si no hay aceptación/soporte. No simular acreditación como hecho real. No activar pagos.
P3: catálogo y mercados masivos (categorías, paginación, búsqueda, relevancia y filtros), vendedor (editar producto, pedidos, inventario, reportes), cuenta, ayuda, soporte y moderación. Recuperar assets históricos de mascota y enlazar representaciones contextuales sin certificar identidad o pago.
P4: identidad/backend aislado, titularidad, concurrencia, restauración, seguridad, pruebas reproducibles, staging y revisión independiente. S00–S07 aún no cerradas. 306 obligaciones iniciales del árbol original más 24 escenarios de decisión; el nodo nuevo suma 3 obligaciones candidatas si se conserva criterio de tres pruebas/nodo (309 + 24), no son casos ejecutados ni garantía de suficiencia. Cubrir además 46 transiciones y 26 guardas; no sumar como requisitos únicos.
OPEN no confirmado: adjudicación completa/por línea, reglas de cambios financiados, cancelación/devolución, consentimiento real de tercero, sesión caducada, costo logístico y comisiones. Estas decisiones deben contrastarse en laboratorio, no promovidas automáticamente.
Sin modificación de HTML R006, main, producción, identidades, permisos ni operaciones reales. Cierre global HOLD. Próximo punto de entrada: R007 sobre esta matriz, empezar por P0.
