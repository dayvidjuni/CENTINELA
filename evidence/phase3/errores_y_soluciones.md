# Errores encontrados y soluciones — phase3 (2026-12-16)

| Problema | Causa | Solución |
|---|---|---|
| Comprobación "solo OpenFlow13" fallaba | El script esperaba comillas que OVS no muestra | Patrón corregido (el valor real era correcto) |
| "controlador desconectado" fallaba justo tras detenerlo | OVS actualiza `is_connected` con retardo | Las pruebas esperan a que OVS registre el cambio |
