# AMA · R005A DELTA04 — Construcción sandbox-first
Fecha: 2026-12-15
Estado: PLAN_PERSISTED / STRUCTURAL_AUDIT_EXECUTED / SANDBOX_NOT_CREATED / NOT_DEPLOYED
Base árbol: e8aed8fd9d9228b8de404dd8d5651e1faf6b27fc.
Plan programable: ama/config/AMA_CONSTRUCTION_PLAN_R005A_DELTA04.json, commit 319a16761bdd65255d0d6aff610a2e35c9891d10.

## Hallazgos observados en el árbol
102 nodos, 39 transiciones, 26 guardas, 86 nodos con guarda. Dos acciones de consulta pública sin guarda específica. WISH.CONTRIBUTE tiene acceso ACCOUNT pero rutas a autenticación para visitante; CART.CHECKOUT mezcla entrada local y guarda de cuenta. En S00 separar intención, navegación de autenticación y ejecución protegida. No corregir semántica por simple supresión de la guarda. La auditoría no constituye prueba de ejecución del sitio.

## Estrategia
Modelo puro con datos sintéticos (L0), integración local con PostgreSQL efímero y navegador (L1), staging segregado autorizado (L2). Sin datos privados reales, claves de producción, red de pagos, correos reales ni efectos externos. Versionar semilla, entorno, configuración, pruebas y resultados. Simular fallos y concurrencia antes de promocionar. Conservar variantes descartadas y motivos medidos.

| Fase | Entregable |
| --- | --- |
| S00 | Sandbox, auditoría y contratos ejecutables |
| S01 | Consumidor base, perfiles acumulables y permisos por recurso |
| S02 | Persistencia multicarrito y editor avanzado |
| S03 | Publicación de deseos, historia, privacidad y saldo sintético |
| S04 | Pedidos multi-vendedor, stock, logística y pagos simulados |
| S05 | Cotizaciones abiertas y operación del vendedor |
| S06 | E2E, resiliencia, accesibilidad, carga y recuperación |
| S07 | Staging, revisión independiente y promoción condicionada |

Las fases son dependencias de construcción, no rondas de duración fija. Cada nodo se asigna una sola vez a su fase primaria, pero pruebas de integración cruzan fases. 102/102 nodos asignados, 306 obligaciones iniciales de prueba (positiva, negativa/límite y navegación/estado por nodo); no son pruebas ejecutadas ni estimación de suficiencia. Los 39 enlaces y 26 guardas requieren casos de integración y seguridad adicionales. Diez experimentos definidos, cero ejecutados en el sandbox. Estimación orientativa: 35–65 días-persona de trabajo equivalente, no calendario ni compromiso; revisar tras S00 y S02.

## Puertas de decisión
S00: demostrar aislamiento, ejecutabilidad reproducible y resolver ambigüedades de entrada. S02: independencia de carritos, control de revisiones, rollback de mover/combinar y no pérdida de información. S03–S04: proyección pública sin PII, reservas y saldos exactos, cero duplicaciones o sobreventa en casos de prueba, expiración y devolución. S05: autorización por proveedor, adjudicación coherente. S06: trazabilidad de cobertura, restauración comprobada, cero defectos críticos abiertos. S07: aceptación independiente y autorización explícita. Ningún paso activa pagos automáticamente.

## Decisiones aún abiertas
Adjudicación completa o por artículo; modelo de aportación reservada, confirmada y reembolsada; quién paga envío/comisiones y cómo se recalculan; política de sustitución y modificaciones financiadas; moderación y consentimiento del beneficiario; límites, retención y eliminación de datos; reglas de proveedor y requisitos legales aplicables; disponibilidad real de registro del consumidor. No se supone verificación externa.

## Protocolo por ronda
REBASE → hipótesis y alternativa → caso sintético → medir → intentar refutar → corregir → persistir código/configuración, evidencia, decisión y residuos → readback. Comparar ROI/POI, riesgo, esfuerzo y reversibilidad. Priorizar soluciones sencillas; no introducir microservicios o event sourcing sin evidencia de beneficio. Siguiente: S00, construir el sandbox y su validador, no desplegar producción.
