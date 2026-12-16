# AMA — Entrega de demostración R020B
15 diciembre 2026 (México). Demostración local; sin backend ni pagos reales.

## Abrir
1. Extraiga el ZIP de GitHub Actions.
2. Abra index.html en un navegador moderno. No necesita npm ni instalar dependencias. Si el navegador impide almacenamiento file://, use un servidor estático local de confianza; CI usó set_content y almacenamiento simulado, no acredita persistencia file://.
3. Use únicamente los datos sintéticos incluidos. Explore Inicio, los tres mercados y espacios personales. La sesión y las operaciones son simuladas.

## Evidencia
- SHA-256 HTML: a02a59da20c532175be010d3f9b499ddb6381167fa0902d7e1a13572efa8f9bd
- Commit ejecutado: 577f24fa9450801c16e153fabb0715bb7b8f13e7
- CI: https://github.com/ivaniaworkshop-commits/mercado-abierto/actions/runs/49685708724 — 671/671 navegador, 64/64 clasificador, 7/7 oráculo. Total 742 comprobaciones, no requisitos únicos.
- EVIDENCE.json: recibo consolidado.
- PROVENANCE.json: genealogía corregida.
- SCOPE_AND_PENDING.json: 103 nodos; 57 básicos de demo, 25 parciales, 21 ausentes (clasificación heredada).
- SHA256SUMS.txt: integridad de los archivos del paquete.

## Límites
No producción, autenticación real, consentimiento real, reserva transaccional, procesamiento financiero ni moderación exhaustiva. Revisión independiente R020B pendiente. No promoción de main.
