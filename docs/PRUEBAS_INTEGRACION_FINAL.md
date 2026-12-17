# Pruebas de integración final — fases 12 y 13

Fecha: 2026-12-16. Todas las pruebas se hicieron sin Internet, con la red de gestión aislada y sin NAT.
Cada resultado tiene su evidencia en `evidence/phase12/`.

## 1. Experimento controlado (fase 12)

El detalle está en [`RESULTADOS_EXPERIMENTALES.md`](RESULTADOS_EXPERIMENTALES.md).

| Prueba | Resultado | Evidencia |
|---|---|---|
| 20 cuarentenas secuenciales de 15 s con el marcador benigno | **20/20 con éxito** | `resultados.csv`, `resultados.json` |
| Gestión de Lab-Cliente disponible durante la cuarentena | 20/20 | ídem |
| Portal disponible desde Lab-Centinela durante la cuarentena | 20/20 (HTTP 200) | ídem |
| Recuperación completa verificada entre ejecuciones | 20/20 | ídem |
| 20 navegaciones ordinarias (160 peticiones) | **20/20**, 0 alertas, **0 aislamientos incorrectos** | `navegacion.csv` |
| Respuesta total (marcador → aislado) | media 135,7 ms · P95 251,0 ms | `resumen_estadistico.csv` |
| Recuperación (fin de la política → portal) | media 185,8 ms · P95 407,7 ms | ídem |
| Duración restaurada a 30 s al terminar | sí (verificado) | `ejecucion.log` |

## 2. Validación de la automatización (`./centinela.sh`, fase 13)

Script: `bash scripts/validar_automatizacion.sh`. Evidencias en `evidence/phase12/automatizacion/`.

| # | Prueba | Resultado |
|---|---|---|
| 1 | Apagado ordenado Cliente → Víctima → Centinela | ✅ 6,4 s; las 3 VMs apagadas |
| 1b | Sin apagado forzado | ✅ solo `virsh shutdown` (ACPI) |
| 2 | **Arranque desde las VMs apagadas** | ✅ 20,6 s; 29 comprobaciones ✔ y 0 ✘ |
| 3 | `iniciar` idempotente (segunda ejecución) | ✅ 5,9 s, sin errores |
| 4 | Dashboard accesible por el túnel de gestión | ✅ HTTP 200, salud `ok` |
| 5 | Portal académico accesible por la red experimental | ✅ HTTP 200, base de datos `ok` |
| 6 | Dashboard dibujado en el navegador (Firefox sin ventana) | ✅ 2 capturas (*Resumen* y *Modo exposición*) |
| 7 | Demostración completa `./centinela.sh demo` | ✅ 17 comprobaciones, 38,4 s |
| 8 | Recuperación automática sin intervención | ✅ 0 cuarentenas activas; portal HTTP 200 desde Lab-Cliente |
| 9 | Funcionamiento sin Internet | ✅ `check_offline`: 24 OK, 0 avisos, 0 fallos; red de gestión `offline` |

`./centinela.sh abrir` lanza Firefox con las dos URLs de los puntos 4 y 5. En la prueba automática se validó con HTTP y con un navegador sin ventana, para no abrir ventanas en el escritorio del usuario.

## 3. Regresión tras los cambios de esta fase

Hubo dos cambios: la API consulta el estado real del controlador al iniciar una demostración, y se hicieron ajustes visuales menores.

| Prueba | Resultado |
|---|---|
| Pruebas unitarias de la API | 9/9 |
| `test_fase9.sh` (API REST) | 20/20 |
| `test_fase10.sh --sin-capturas` (dashboard, con una demostración real paso a paso) | 15/15 |
| `test_fase11.sh` (métricas) | 11/11 |
| Demostraciones reales desde el modo exposición (1366×768 y 1920×1080) | 12/12 pasos cada una |

Registro: `evidence/phase12/regresion.log`.

## 4. Incidencias encontradas y corregidas

1. **Rechazo de una demostración lanzada justo al terminar la anterior (HTTP 409).**
   - **Síntoma:** una demostración iniciada inmediatamente después de otra se rechazaba aunque no hubiera ninguna cuarentena real.
   - **Causa:** la API comprobaba «hay cuarentena activa» con la copia de su bucle en vivo, que puede ir algo por detrás del controlador.
   - **Efecto:** afectaba también al botón «Repetir demostración».
   - **Corrección:** se consulta el controlador en el momento de iniciar.
   - **Resultado:** 0 rechazos en las 20 ejecuciones posteriores.

   El intento interrumpido se conserva aparte (`evidence/phase12/intento1_descartado_por_arnes/`).
2. **Ajustes visuales del modo exposición:**
   - etiquetas y rótulos un 32 % más grandes (12 % en el resto del dashboard);
   - los avisos aparecen en la esquina inferior izquierda, sin tapar los indicadores;
   - los equipos que no están en foco se atenúan menos (opacidad 0,5) y los servidores siguen visibles (0,85);
   - el rótulo de cuarentena se colocó encima del candado para no tapar el switch.

   Verificado a 1366×768 y 1920×1080 (`evidence/visual_final/`).

## 5. Estado final del laboratorio

- 3 VMs encendidas y todos los servicios activos.
- Ninguna cuarentena activa.
- Duración de la cuarentena: **30 s**.
- Red de gestión aislada; dashboard en `http://127.0.0.1:8090/` y portal en `http://127.0.0.1:8088/`.
