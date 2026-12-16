# AMA VISUAL R001 · H03 — entrega a H00

## Candidato
- Base compuesta autorizada: `2cc37d27b7b07faa8977e9e3fc8b3e571a0185f6` (R028, run 49720013532 SUCCESS).
- Pin funcional y visual: `fd7832eae152866fc276ab7888c938b06d0896db`.
- Rama exclusiva: `ama/visual-r001/h03`.
- Cambios de producto de backend: ninguno. `ama_h03.py` y `app.js` originales conservados. El adaptador visual reutiliza `api()` y `bind()`; el único payload complementario de borrador omite notas vacías y admite A/B. No crea un motor financiero.
- Archivos: `source/app/rio_pey_codi/static/ama/h03/{index.html,visual.css,visual.js,photo-sprite.webp}`.
- Vista autónoma sin motor: `ama/demo/visual-r001/h03/preview.html`. Abrir el archivo descargado en el navegador. No hay solicitudes ni mutaciones; únicamente filtros de ejemplos y navegación.
- Prueba visual: `source/app/tests/ama_h03/test_visual_r001.py`; CI exclusiva `.github/workflows/ama-visual-h03.yml`.

## Ejecución local funcional
Desde la raíz de un checkout de la rama visual (Python 3.12 recomendado):
```bash
python -m pip install -e 'source/app[test]'
H03_TEST_MODE=1 H03_TEST_DATABASE_URL=sqlite:////tmp/ama-h03-visual.db PYTHONPATH=source/app:source/app/tests python -m ama_h03.harness
```
Abrir http://127.0.0.1:8073/h03/ . Usar exclusivamente archivo SQLite nuevo de prueba. El harness escucha loopback. No exponerlo ni apuntarlo a bases existentes.

PowerShell:
```powershell
$env:H03_TEST_MODE="1"
$env:H03_TEST_DATABASE_URL="sqlite:///ama-h03-visual-fixture.db"
$env:PYTHONPATH="source/app;source/app/tests"
python -m ama_h03.harness
```

Trayectoria: comprador A → consentimiento → guardar → vista previa → confirmar publicación → cambiar a comprador B en fixture → buscar → ficha → seleccionar importe → revisar/reservar → confirmación simulada → recibo. Regresar a A para consultar Mis deseos. Para AccountService compuesto usar /ama/h03/ mediante H00, sin selector fixture.

## Semántica y restricciones
- Galería de inspiración explícitamente ilustrativa y sin botones de aportación; no se mezcla con el resultado de /wish/list.
- Proyección pública desde API, render de texto con textContent; fotos IA locales, sin personas, sin CDN. Categorías visuales inferidas solo por IDs sintéticos A/B (no taxonomía oficial).
- Meta y obligaciones de API, centavos enteros; barras verde = confirmado simulado, amarillo = pendiente; saldo no aplicado separado. CONFIRMED no es liquidación, NOT_VERIFIED siempre. UNAPPLIED no es reembolso. CANCELLED se etiqueta solo si lo devuelve el motor; no se añade una acción de cancelación inexistente.
- El titular obtiene agregados y borradores autorizados. Historial de acciones de esta sesión, no historial exhaustivo de aportantes ni consulta privada de terceros. Comprobante individual por ID y autorización API.
- Publicación requiere consentimiento y token de preview; editar campos deshabilita confirmación. Motor mantiene allowlist sintética, revisiones, CSRF, propiedad, obligaciones y gates.
- Selector de destino se construye desde líneas de la ficha del motor. El editor recibe ID del carrito propio; no infiere cart_id desde DTO de deseos. H00 conecta selector de comprador y sesión; integración final H00 no realizada por H03.

## Evidencia
- Run 49721447793 (pin anterior visual): 99 passed, 1 skipped + 1 browser compuesto passed; ZIP 16963843338.
- Run 49721668226 (notas A/B y destinos dinámicos): 99 passed, 1 skipped + 1 browser compuesto passed; ZIP 16964331556 (614211 bytes, SHA256 API/log 4e0ff425d1c2e191c60173c7e80d111885f9b613557c44a95be3ccdc0e650569).
- Run 49722218058: pin final con fotos IA terminal SUCCESS; job 153168245915, 99 passed/1 skipped/1 warning (22.35s) y 1 browser compuesto PASS (9.29s). ZIP 16965245291, 826435 bytes, SHA256 API/log MATCH 575418cbb6bdee9cf3b70fc13d6825199ea3ab0a1a93468470dfab4afd63815b; rehash independiente pendiente. El test genera cuatro PNG y dos JUnit; inspección visual independiente de los PNG no realizada.
- Foto WebP: blob bf20ab744758e0c7e0aac46d7ea15aa77bc8aaba, 6454 bytes; SHA256 local dccd1ec614269749e47201fa267448585c1021337efeab3d06e478f24016b2b4; identidad git coincidente al crear.
- No main, despliegue, dinero ni datos personales reales. No certifica aceptación contractual completa.
