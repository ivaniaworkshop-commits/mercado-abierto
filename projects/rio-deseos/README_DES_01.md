# RÍO Deseos · DEV-DES-01 · bloque de lista de deseos (local, offline)

Componente de tema Shopify (Liquid + JS + CSS) para añadir variantes reales a una **lista de deseos en borrador**, guardada solo en el navegador. No toca el carrito nativo ni el checkout, no genera enlaces de cobro ni QR y no procesa pagos. La capacidad de aportes está apagada (ruta C).

- **Autor:** Claude.
- **Integración:** candidato de fuentes editables para revisión.

## Archivos

| Ruta | Qué es |
|---|---|
| `extensions/deseos/blocks/deseo.liquid` | Bloque de app (`target: "section"`): selector de variante, cantidad, lista y simulación opcional |
| `extensions/deseos/assets/deseo.js` | Script clásico sin dependencias. Núcleo puro más montaje de la UI. Expone `globalThis.RioDeseos` |
| `extensions/deseos/assets/deseo.css` | Estilos acotados a `.rio-deseo`, mobile-first, que heredan la tipografía y el color del tema |
| `extensions/deseos/shopify.extension.toml` | `name` + `type = "theme"`, el formato documentado en shopify.dev para theme app extensions |
| `tests/test_deseo.mjs` | 21 pruebas offline con `node:test` |

## Cómo probar

```bash
node --test tests/test_deseo.mjs      # desde la raíz del módulo; Node 18+ (probado con v22.23.5)
```

No instala nada ni usa la red. El script se carga en un contexto `vm` donde `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` y `sendBeacon` son trampas: si alguno se llamara, la prueba fallaría. La UI se prueba con un DOM falso en el que asignar `innerHTML` lanza un error.

## Contrato implementado

- **Variante:** el ID es siempre **texto**. Se acepta numérico (`"123"`) o GID (`gid://shopify/ProductVariant/123`) y se guarda la parte numérica tal cual, sin pasar por `Number`, así que un ID de 23 dígitos queda intacto. Un `Number` como ID se rechaza.
- **Cantidad:** entero de 1 a 99. Se rechazan `0`, negativos, decimales, `1e3`, `0x10`, texto y vacío.
- **Dedup por variante:** volver a añadir una variante suma la cantidad, con tope de 99.
- **Renglones:** máximo 5 distintos.
- **Moneda:** solo MXN. En una tienda con otra moneda no se puede añadir nada.
- **Agotado o ausente:** una variante agotada no se añade. Cada línea guardada se marca como `SOLD_OUT`, `MISSING` (el producto ya no tiene esa variante) o `UNVERIFIED` (es de otro producto). Con agotados o ausentes, el envío se bloquea.
- **Precio:** `variant.price` en centavos. Solo es **orientativo**, se muestra como "no es una cotización ni un cobro" y **nunca** se envía.
- **Borrador** (`localStorage`, clave `rio-deseos:draft:v1`): contiene `schema`, `currency`, `revision` y líneas con `variantId`, `productId`, `label`, `imageUrl`, `unitPriceMinor` y `quantity`. No guarda datos personales, tokens ni credenciales. Si el JSON está dañado, se reinicia sin lanzar errores y se descartan los renglones inválidos.
- **Envío futuro** (`buildSubmission`): `{revision, consentVersion, currency, lines:[{variantId: GID, quantity}]}`. No lleva precios, importes ni referencia; la referencia la deriva el servidor. Destino previsto: `POST /v1/lists` y `POST /v1/lists/{id}/submit`.
- **Adaptadores:**
  - `createLiveAdapter()` está **deshabilitado**, no contiene código de red y devuelve `LIVE_DISABLED`.
  - `createFixtureAdapter()` es una simulación local etiquetada. Calcula la meta con los precios que renderizó Liquid, no con los guardados en el navegador, y no envía nada.
- **Summary del servidor** (`sanitizeSummary`): lista blanca `{state, asOf, provisional, targetMinor, appliedMinor, lines:[{label, targetMinor, appliedMinor}]}`. Cualquier otro campo (dirección, GID de pedido, aportantes, token…) se descarta. También se rechazan montos negativos o no enteros, y `appliedMinor > targetMinor`.
- **Texto:** todo se pinta con `textContent` o `setAttribute`. No hay `innerHTML`, `insertAdjacentHTML`, `eval` ni `document.write`. Las imágenes solo se aceptan con `https://` o `//`.

## Ajustes del bloque (editor de temas)

| Ajuste | Por defecto |
|---|---|
| Título | `Lista de deseos` |
| Texto del botón | `Añadir a mi lista de deseos` |
| Producto (si el bloque no está en una plantilla de producto) | — |
| Mostrar envío a revisión SIMULADO | **apagado** |

Con la simulación encendida aparece un recuadro "SIMULACIÓN (fixture)" con casilla de consentimiento de prueba (`fixture-consent-v0`).

## Accesibilidad y móvil

- Labels asociados a cada campo y región `role="status"` con `aria-live="polite"`.
- `aria-label` en "Quitar" y foco devuelto al botón de añadir.
- Objetivos táctiles de 44 px y `:focus-visible`.
- Respeto de `prefers-reduced-motion` y `forced-colors`.
- `inputmode="numeric"` y diseño de una columna por debajo de 640 px.

## Resultado de pruebas (laboratorio original, Node v22.23.5)

`node --test tests/test_deseo.mjs` → **21/21 PASS**, 0 fallos y 0 omitidas.

| # | Caso | Resultado |
|---|---|---|
| 01 | Alta | PASS |
| 02 | Dedup (numérico y GID) y tope 99 | PASS |
| 03 | Cantidad inválida | PASS |
| 04 | Límite de 5 | PASS |
| 05 | Variante agotada o ausente y envío bloqueado | PASS |
| 06 | Moneda distinta de MXN | PASS |
| 07 | Identificador largo intacto | PASS |
| 08 | Edición y remoción | PASS |
| 09 | JSON dañado y storage que lanza | PASS |
| 10 | Texto no interpretado como HTML | PASS |
| 11 | Sin llamadas live (flujo completo) | PASS |
| 12 | El envío no lleva importes | PASS |
| 13 | Summary en lista blanca | PASS |
| 14 | Persistencia sin datos personales | PASS |
| 15 | UI: edición, remoción, agotado, USD y simulación | PASS |
| 16 | autoInit, doble carga y storage que lanza | PASS |
| 17 | Aportes apagados y sin textos de cobro | PASS |
| 18 | Liquid: salidas escapadas | PASS |
| 19 | Schema JSON y sin carrito ni checkout | PASS |
| 20 | Accesibilidad y móvil (estático) | PASS |
| 21 | Formato del TOML | PASS |

**Control de mutación.** Cinco defectos introducidos a propósito hacen fallar pruebas, y al restaurar el original todo vuelve a 21/21:

| Defecto introducido | Pruebas que fallan |
|---|---|
| `innerHTML` en el nombre | 4 |
| Quitar el límite de 5 | 1 |
| Precio en la carga de envío | 1 |
| ID convertido con `Number` | 1 |
| No limpiar caracteres de control | 1 |

## Limitaciones y riesgos (lo que NO está validado)

1. **Liquid no se renderizó en Shopify.** No hay intérprete Liquid ni Shopify CLI en el entorno. Las pruebas 18–20 son estáticas (escape, schema, balance de etiquetas). Falta correr `shopify app dev` o Theme Check en una tienda de desarrollo, y eso requiere autorización.
2. **El TOML no se probó con el CLI.** Sigue el formato mínimo documentado, pero no se ha corrido `shopify app build`. Puede hacer falta `package.json` o `handle` según la versión del CLI.
3. **`target`.** La documentación de Shopify muestra `section`, y en la versión más reciente también `content`; las dos se describen como compatibles. Se dejó `section`. Si el CLI lo pide, conviene confirmarlo.
4. **Multimoneda.** `variant.price` y `cart.currency.iso_code` usan la moneda de presentación del visitante. Si la tienda tiene Markets con otras monedas, esos visitantes no pueden añadir nada, a propósito.
5. **`localStorage`** es por navegador y dispositivo. La lista solo vive en el servidor después del envío real, que hoy está deshabilitado.
6. **Disponibilidad.** Solo se verifica para las variantes del producto de la página; las demás quedan `UNVERIFIED`. La verificación definitiva corresponde al servidor (integración futura).
7. **Transporte por comentarios de GitHub.** Al guardar, GitHub reescribe ciertos literales (secuencias de escape Unicode de caracteres nulos y HTML con atributos peligrosos), incluso dentro de bloques de código. Por eso el código limpia los caracteres de control por código de carácter y la prueba arma la cadena XSS por partes. Verificar siempre por SHA256.
8. **Navegador real.** La UI se probó con un DOM falso, no en un navegador ni con lector de pantalla.

## Diferencia con un bloque Liquid portable

El mismo `deseo.liquid` funciona como sección o snippet de tema normal si se cambia `{% schema %}` y se copian los assets a `assets/` del tema. Se entregó como app block porque el encargo lo pide como extensión de tema.

## Lo que no hace (límites de la demostración)

Sin pagos, sin cobros, sin QR, sin despliegue, sin instalación en tienda, sin merge a main, sin credenciales y sin llamadas a APIs vivas.

## Nota de alcance

Resultados anteriores reportados por el autor original; no equivalen a nueva ejecución o aceptación. Evidencia posterior parcial: Liquid con stubs y navegador local para Deseos; WordPress local sin WooCommerce para Caja QR. No se verificó tienda nativa ni pago. Documentación saneada; lógica y pruebas preservadas.
