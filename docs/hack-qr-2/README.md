# DIAG-INT-01 · Integración y publicación editable

Dos módulos DEMO independientes en una rama aislada. No integración de backends ni cobros.

```mermaid
flowchart TD
  A["Autorización directa: fuentes DEMO editables<br/>Sin pagos, despliegue, merge ni credenciales"] --> B["Rebase: main de solo lectura"]
  B --> D["Deseos DEV-DES-01<br/>6 archivos · READY_LOCAL"]
  B --> C["Caja QR DEV-CAJA-01<br/>7 archivos · READY_LOCAL"]
  D --> H{"¿13/13 SHA-256 de origen coinciden?"}
  C --> H
  H -- "No" --> X["HOLD: corregir fuente, no publicar"]
  H -- "Sí" --> S["Auditar código y privacidad"]
  S --> G{"¿Solo DEMO y material publicable?"}
  G -- "No" --> X
  G -- "Sí" --> R["Sanear documentación; conservar lógica y pruebas<br/>Crear manifiesto de publicación"]
  R --> T["Evidencia anterior: Node 21/21; PHP 19/19<br/>Liquid 5/5; navegador local 18/18<br/>WordPress sin WooCommerce: instalación local"]
  T --> P{"¿Rama aislada sin despliegue ni merge?"}
  P -- "No" --> X
  P -- "Sí" --> I["Agrupar en projects/rio-deseos/<br/>y projects/rio-caja-qr/"]
  I --> J["Publicar código, Mermaid y manifiesto<br/>Commit aislado; main intacto"]
  J --> K["Revisor independiente: IDs de buzón,<br/>rama, commit, blobs y hashes"]
  K --> L{"¿Readback independiente coincide?"}
  L -- "No" --> Q["HOLD: discrepancia; corregir por delta"]
  Q --> S
  L -- "Sí" --> M["Fuentes editables verificadas<br/>PUBLIC_SOURCE_DEMO; no runtime"]
  M --> N["Pendientes: Shopify dev, WooCommerce real,<br/>concurrencia y proveedor vivo"]
  N --> O{"¿Autorización y entorno de prueba específicos?"}
  O -- "No" --> Z["HOLD: offline, cero cobros"]
  O -- "Sí" --> Y["Nuevo alcance de pruebas aisladas<br/>No incluido en esta publicación"]
  classDef done fill:#d9f2dd,stroke:#2e7d32,color:#1b3d1f
  classDef hold fill:#fff1cc,stroke:#b7791f,color:#5a3d00
  classDef blocked fill:#fbdada,stroke:#c62828,color:#5c1111
  classDef human fill:#e3ecfb,stroke:#1f4f9c,color:#10284f
  class D,C,T done
  class X,Q,Z blocked
  class K,L,N,O hold
  class A,G,P human
```

[Mermaid editable](DIAG_INT_01_integracion_publicacion.mmd) · [Deseos](../../projects/rio-deseos/README_DES_01.md) · [Caja QR](../../projects/rio-caja-qr/rio-caja-qr/README.md) · [Manifiesto SHA-256](MANIFEST.sha256) · [Estado](ESTADO.md).

Revisión independiente pendiente. Sin despliegue ni merge.
