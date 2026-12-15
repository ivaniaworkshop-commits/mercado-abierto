# AMA · DEMO R005 — Corrección de regresiones y ampliación del editor
Fecha: 2026-12-15
Estado: IMPLEMENTED_LOCAL / TEST_PASS_IN_SCOPE / PUBLIC_READBACK_PASS / NOT_DEPLOYED
Base R004: 1cfec1d932be08dbe982ca6d66d28ac3142641b6.
HTML: ama/demo/r005/index.html; commit 7c5ba44995471006745743f816df39663d691469; blob 2a0cd4a241dea9a652fbbcf6850022bf15079f15; 50783 bytes; SHA-256 6173e71bbe696a11b5c2fe59c50791ccb09ee5ec7b8b89feee9b71a2d96510c5; coincidencia local/GitHub por blob y readback exacto.

## Delta y defectos
F01: evitar re-render redundante de misma ruta y preservar historia no publicada por carrito. Comprobado también al alternar mercados. No acredita recuperación integral de todos los formularios o sesión real.
F02: retiro de publicación exige sesión de prueba; edición económica pública también protegida por sesión local y obligaciones. No acredita autorización real por titular.
F03: etiqueta de stock coherente en tarjetas del mercado vendedor.
F04: retiro de stock cero del carrito activo y otros carritos/deseos sintéticos afectados, incidencia persistida con cantidad, precio y aporte original, pausa de publicación; decisión explícita de retirar o sustituir en caso sin aporte; fondos preservados y conciliación pendiente en caso financiado. Repetir reconciliación no duplica incidencias del caso ensayado. No se reanuda automáticamente la publicación.
F05: botones primarios usan gradiente #086a6c a #143c50: contraste blanco en extremos 6.386:1 y 11.719:1, respectivamente, frente a 2.973:1 anterior en extremo #14a6aa. Verificado estilo computado; no auditoría integral WCAG.

## Editor y reglas
Objetivo, notas privadas y presupuesto orientativo independientes por carrito; nota y prioridad por artículo; orden original, por prioridad, vendedor y nombre; sustitución explícita con validación de stock; simulador local de cambios de precio y existencia. R01 aumento: actualizar total y preservar aportes. Reducción por debajo de aportes: incidencia, pausa, no reasignación automática. R02 agotado: retirar y pedir decisión, conservar obligaciones. Conversión de importes positivos en centavos enteros sin aceptar más de dos decimales; corregida tras descubrir redondeo a cero de fracción de centavo.
DELTA de cobertura respecto a R004 (sin reclasificación integral): CART.EDIT.INFO, NOTES, BUDGET, REPLACE, LINE_NOTE incorporados en alcance local básico; CART.EDIT.SORT parcial (sin categorías); CART.EDIT.REPRICE parcial (simulación, no catálogo externo); CART.EDIT.PRIVATE y PUBLICATION mejoran, todavía parciales. Sin nuevo porcentaje global. Se preservan tres mercados y espacios personales, mascota estática y paleta.

## Pruebas observadas
2/2 sintaxis Node; 43/43 Chromium local offline sobre HTML final cargado en memoria, almacenamiento simulado, aceptación de diálogos durante los casos. Primera batería 40/40; tres casos adicionales tras corrección de centavos y nueva auditoría. Cero errores JS y solicitudes externas observadas en recorrido final. Seis vistas a 375px sin desbordamiento horizontal en casos ensayados.
01. PASS — market buy default
02. PASS — independent sell
03. PASS — independent rfq
04. PASS — independent buy
05. PASS — editor
06. PASS — F01 redundant navigation
07. PASS — F01 draft after market switch
08. PASS — metadata and budget
09. PASS — line note and priority
10. PASS — sort priority
11. PASS — replace preserves quantity
12. PASS — publish requires login
13. PASS — publish history
14. PASS — private notes not exposed
15. PASS — F02 logout unpublish rejected
16. PASS — F02 logged owner can unpublish
17. PASS — funded simulated
18. PASS — reprice increases cart objective
19. PASS — repricing preserves confirmed
20. PASS — minor units exact and invalid fractions rejected
21. PASS — price decrease below confirmed held
22. PASS — F04 removed funded stock line
23. PASS — funded stock paused
24. PASS — stock removal idempotent
25. PASS — F04 user action notice
26. PASS — F03 stock label
27. PASS — paused wish not public
28. PASS — pending issue prevents republish
29. PASS — duplicate no ledger no issues
30. PASS — unfunded remove and decision
31. PASS — unfunded replacement resolved
32. PASS — metadata independent
33. PASS — new RFQ appears
34. PASS — new product appears
35. PASS — F05 dark primary endpoints
36. PASS — no runtime errors
37. PASS — no external requests
38. PASS — mobile market buy
39. PASS — mobile workspace buy
40. PASS — mobile market sell
41. PASS — mobile workspace sell
42. PASS — mobile market rfq
43. PASS — mobile workspace rfq
Runner local AMA_R005_TEST_RUNNER.py SHA-256 efd3a0c869fff04e0bd68908137b75919283fac0b04677b55fcbdcc8a4c84148; recibo local AMA_R005_TESTS.json SHA-256 59788ed6598b8fa5a0caba743dc8dede358a2377637fc9f848e1fc853cd5da45. No se afirma persistencia de esos dos archivos en GitHub. La lista de resultados se persiste aquí. No CI Cero global, no apertura file:// ni almacenamiento nativo tras recarga verificados.

## Residuos
R006 candidato: beneficiario con representación genérica, notas públicas explícitas, vista previa, control de versiones e historial/restauración, filtros y borrado protegido, completar reconciliación del árbol. Sigue pendiente cotización avanzada, logística, conciliación/reasignación de excedentes, autenticación real y backend, protección de formularios restantes y recuperación tras concurrencia, integración completa de mascota histórica, pruebas completas de guardas/transiciones y staging. Pausar Deseo afectado por inventario y bloquear resolución de aportes hasta conciliación son guardas conservadoras de diseño; no autorización para mover fondos. Datos exclusivamente sintéticos. No cambios de main, producción, permisos, cuentas ni pagos reales.
