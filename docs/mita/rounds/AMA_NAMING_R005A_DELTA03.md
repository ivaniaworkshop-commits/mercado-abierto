# AMA · R005A · Delta 03 — Corrección de nombre
Fecha: 2026-12-15
Estado: NAMING_CORRECTED / CONFIG_PERSISTED / NOT_DEPLOYED
Base: 70f2537a32691fb24a9ecbef7d6f2a2ef3b4a16a.

## Decisión del usuario
AMA y la referencia anterior «MITA» designan la misma aplicación. MITA fue un error de dedo, no una aplicación, marca, módulo ni servicio independiente. El nombre vigente es AMA.

## Delta ejecutado
- Se genera AMA_FLOW_TREE/1, versión R005A.DELTA03, en mita/config/AMA_FLOW_TREE_R005A_DELTA03.json; commit 3974ac574b284e94190b58b02407fcd526c4ddd0.
- La raíz SITE se llama AMA. Se elimina SITE.AMA y su transición redundante hacia SITE.HOME. No se alteran los restantes identificadores de flujo.
- 102 nodos, 39 transiciones, 26 guardas, 30 nodos del editor de carritos. Validación estructural: PASS; readback exacto del JSON: PASS.
- Se conservan los tres perfiles, los tres módulos comerciales, las reglas de carrito privado/público, el registro obligatorio para comprar y los requisitos de edición multicarrito.
- El nombre MITA permanece solo como referencia histórica o identificador técnico heredado hasta una migración controlada. No se reescribe historia ni se renombra la rama existente. No se crean servicios adicionales.

## Alcance
Configuración corregida y persistida. No se ha cambiado el frontend desplegado, nombres de rutas, archivos de código, servicios, dominios, main, permisos ni pagos. La próxima implementación debe emplear AMA en interfaces y documentación nueva, conciliando los nombres técnicos heredados sin romper compatibilidad. No se ejecutaron pruebas funcionales.
