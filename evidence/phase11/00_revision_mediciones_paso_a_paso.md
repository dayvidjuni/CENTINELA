# Revisión de mediciones: modo automático vs. paso a paso (2026-12-16T11:53:06-05:00)

## Problema (versión anterior, mismas condiciones; pausas simuladas de 8 s)
### v1 auto
   Sincronizando relojes de las VMs con el anfitrión (agente QEMU, sin red):
   Expiración → portal accesible de nuevo (relojes VM): 1901 ms
   Aislamiento observado desde el anfitrión:           32448 ms
### v1 paso
   Sincronizando relojes de las VMs con el anfitrión (agente QEMU, sin red):
   Expiración → portal accesible de nuevo (relojes VM): 7116 ms
   Aislamiento observado desde el anfitrión:           38059 ms

Observación del usuario (pausas manuales reales): Expiración → portal 24919 ms; aislamiento observado 55872 ms.

## Tras la corrección (monitor independiente en Lab-Cliente + verificaciones inmediatas)
### demo_v2_auto_0s
   Duración configurada:                                  30 s
   Duración efectiva de la política (aplicada → finalizada): 30797 ms
   Interrupción efectiva de conectividad (monitor en Cliente): 31041 ms
   Recuperación efectiva (fin de la política → portal OK): 346 ms
   Comprobación manual del portal (paso 14):              11:47:19, 1421 ms después del fin
   Duración total de la presentación desde el marcador:  32380 ms
   RESULTADO: demostración completada con éxito (17 comprobaciones).
### demo_v2_paso_20s
   Duración configurada:                                  30 s
   Duración efectiva de la política (aplicada → finalizada): 30480 ms
   Interrupción efectiva de conectividad (monitor en Cliente): 30657 ms
   Recuperación efectiva (fin de la política → portal OK): 203 ms
   Comprobación manual del portal (paso 14):              11:52:56, 55904 ms después del fin
   Duración total de la presentación desde el marcador:  86455 ms
   RESULTADO: demostración completada con éxito (17 comprobaciones).
### demo_v2_paso_8s
   Duración configurada:                                  30 s
   Duración efectiva de la política (aplicada → finalizada): 30984 ms
   Interrupción efectiva de conectividad (monitor en Cliente): 30971 ms
   Recuperación efectiva (fin de la política → portal OK): 63 ms
   Comprobación manual del portal (paso 14):              11:49:01, 7349 ms después del fin
   Duración total de la presentación desde el marcador:  38423 ms
   RESULTADO: demostración completada con éxito (17 comprobaciones).
