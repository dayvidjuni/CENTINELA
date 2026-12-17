# Errores encontrados y soluciones — phase4 (2026-12-16)

| Problema | Causa | Solución |
|---|---|---|
| Conectividad marcada como fallo con 0 % de pérdida | El parser leía 12 líneas y el resumen de ping está en la 14 | Parser por secciones |
| MAC `fe:54:00:…` aprendidas en la red experimental | Las tap del anfitrión emiten tramas IPv6 al levantarse | Regla OpenFlow de descarte `drop_src_macs` (prioridad 90) |
| Fallo puntual de la prueba 1 de fase 4 | Se ejecutó mientras el controlador reconectaba tras la fase 3 | Espera inicial a que el controlador esté conectado |
