# Resultados experimentales — fase 12

**Experimento:** `fase12-20261216-232258`.
**Fecha:** 2026-12-16, de 23:23:00 a 23:30:08 (hora de Perú); en UTC, 2026-12-17 04:23:00–04:30:08.
**Datos:**
- `evidence/phase12/resultados.csv` y `resultados.json`: una fila por ejecución;
- `navegacion.csv`: las comprobaciones de navegación;
- `resumen_estadistico.csv` y `resumen_estadistico.json`: el resumen estadístico;
- `graficas/`: las gráficas;
- `demostraciones_completas.json`: el registro del servidor paso a paso.

**Reproducción:**
```bash
.venv-api/bin/python scripts/experimento_fase12.py --n 20 --nav 20 --duracion 15
/usr/bin/python3.12 scripts/analisis_fase12.py
```

## 1. Metodología

| Aspecto | Valor |
|---|---|
| Escenario | Escenario predefinido `cuarentena` del servidor. El marcador benigno de Lab-Cliente (`/centinela-demo/cuarentena` y cabecera `X-Centinela-Demo`, SID 9100003) recorre Suricata → procesador de alertas → OS-Ken (2 flujos DROP de prioridad 200 con `hard_timeout`) → expiración → recuperación. No hay tráfico ofensivo. |
| Tamaño de muestra | **20** cuarentenas consecutivas de **15 s**, más **20** navegaciones ordinarias de 8 peticiones cada una (160 peticiones). |
| Ejecución | Secuencial y automática. Antes de cada ejecución se exige el reposo completo: ninguna cuarentena activa, ninguna demostración en curso y el portal respondiendo HTTP 200 desde Lab-Cliente. Lo mismo se verifica después de cada ejecución. |
| Monitor | Monitor independiente en el servidor: sondea el portal desde Lab-Cliente por la red experimental. Pausa de 0,1 s más la latencia del sondeo (hasta 3 s si no hay respuesta); hubo 46–50 sondeos por ejecución. |
| Origen de los tiempos | La alerta registrada (marca de tiempo de Suricata y del procesador), el controlador (aplicación con barrera OpenFlow) y el monitor (pérdida y recuperación del portal). Todo usa el reloj de Lab-Centinela, salvo la marca del paquete; los relojes de las VMs se sincronizaron antes de empezar (`sync_clocks.sh`). |
| CPU y RAM | Colector de la API (`/dispositivos`). Lee cada ~5 s, así que hubo 4–5 lecturas por ejecución, que se agregan en media y máximo. |
| Navegación ordinaria | Sesión real desde Lab-Cliente: `GET /`, `POST /api/login`, `GET /api/me`, `/api/courses`, `/api/grades`, `/api/schedule` y `/api/dashboard`, y `POST /api/logout`. Tras cada sesión se esperan 3 s y se cuentan las alertas y las cuarentenas nuevas de Lab-Cliente. |
| Separación | Solo se usan las demostraciones lanzadas por este experimento, identificadas por su `demo_id`. Los experimentos anteriores no se mezclan. |
| Estadísticos | Media, mediana, mínimo, máximo, desviación estándar muestral (n−1) y percentil 95 por interpolación lineal. Se calculan sobre las ejecuciones con éxito; el porcentaje de éxito incluye todas. |
| Configuración | La duración se cambió a 15 s solo durante el experimento y se **restauró a 30 s** al terminar (verificado). |

### Definición de cada medida

| Medida | Desde → hasta |
|---|---|
| Detección | Marca del paquete en Suricata → alerta registrada por el procesador |
| Procesamiento | Decisión de la política dentro del procesador |
| Aplicación OpenFlow | Orden al controlador → 2 flujos DROP confirmados por barrera OpenFlow |
| Evento → política | Marca de Suricata → cuarentena aplicada |
| **Respuesta total** | Envío del marcador desde Lab-Cliente → cuarentena aplicada en el switch |
| Duración efectiva | Política aplicada → fin registrado por el controlador |
| Interrupción observada | Primer sondeo fallido → primer sondeo correcto del monitor |
| **Recuperación** | Fin de la política → primer acceso correcto al portal desde Lab-Cliente |

## 2. Resultados de las 20 cuarentenas

| Métrica | Unidad | n | Media | Mediana | Mín | Máx | Desv. est. | P95 |
|---|---|---|---|---|---|---|---|---|
| Detección | ms | 20 | 117,50 | 119,08 | 24,37 | 249,87 | 69,42 | 230,10 |
| Procesamiento | ms | 20 | 9,83 | 9,21 | 4,77 | 14,92 | 2,90 | 14,42 |
| Aplicación OpenFlow | ms | 20 | 4,50 | 4,42 | 2,14 | 7,51 | 1,41 | 6,49 |
| Evento → política | ms | 20 | 123,30 | 124,40 | 30,07 | 253,62 | 69,88 | 235,80 |
| **Respuesta total** | ms | 20 | **135,70** | 134,50 | 39,40 | 266,00 | 71,47 | 250,99 |
| Duración efectiva (configurada 15 s) | ms | 20 | 15 620,45 | 15 648,50 | 15 043,00 | 15 959,00 | 265,87 | 15 952,35 |
| Interrupción observada | ms | 20 | 15 584,46 | 15 697,05 | 14 857,70 | 16 045,30 | 273,32 | 15 765,24 |
| **Recuperación** | ms | 20 | **185,79** | 161,30 | 16,30 | 411,90 | 137,35 | 407,72 |
| Sondeos del monitor | sondeos | 20 | 48,35 | 48 | 46 | 50 | 1,39 | 50 |
| CPU media de Lab-Centinela | % | 20 | 2,04 | 2,08 | 1,72 | 2,23 | 0,15 | 2,22 |
| CPU máxima de Lab-Centinela | % | 20 | 2,67 | 2,60 | 2,20 | 4,20 | 0,40 | 2,96 |
| RAM de Lab-Centinela | % | 20 | 18,03 | 18,10 | 17,73 | 18,18 | 0,15 | 18,18 |
| RAM de Lab-Centinela | MiB | 20 | 706,2 | 709,3 | 693,6 | 710,8 | 6,1 | 710,4 |
| CPU media de Lab-Victima | % | 20 | 0,62 | 0,58 | 0,36 | 0,90 | 0,15 | 0,85 |
| CPU media de Lab-Cliente | % | 20 | 2,11 | 2,05 | 1,32 | 3,82 | 0,59 | 2,77 |

| Indicador | Resultado |
|---|---|
| Ejecuciones con éxito | **20/20 (100 %)**; ninguna fallida y ninguna descartada |
| Rechazos al iniciar (reintentos) | 0 en las 20 ejecuciones |
| Administración (gestión) de Lab-Cliente disponible durante la cuarentena | **20/20 (100 %)** |
| Portal académico disponible desde Lab-Centinela durante la cuarentena (HTTP 200) | **20/20 (100 %)** |
| Recuperación completa verificada después de cada ejecución | **20/20 (100 %)** |
| Exceso medio de la duración efectiva sobre la configurada | 620,5 ms (máximo 959 ms) |

## 3. Navegación ordinaria (falsos positivos)

| Indicador | Resultado |
|---|---|
| Sesiones con éxito | **20/20 (100 %)** |
| Peticiones con respuesta 200 | 160/160 (ninguna distinta de 200) |
| **Aislamientos incorrectos** | **0** |
| Alertas generadas por la navegación | 0 |
| Tiempo por sesión completa (8 peticiones) | media 82,6 ms · mediana 81,1 ms · mín 76,4 · máx 99,8 · desv. 6,1 · P95 94,5 ms |

## 4. Gráficas (`evidence/phase12/graficas/`, SVG y PNG)

1. `01_respuesta_por_ejecucion`: detección, procesamiento, OpenFlow y respuesta total en cada ejecución.
2. `02_recuperacion_por_ejecucion`: recuperación tras el fin de la política.
3. `03_duracion_efectiva`: duración efectiva frente a los 15 s configurados.
4. `04_cpu_centinela`: CPU media y máxima de Lab-Centinela.
5. `05_distribucion_tiempos`: diagramas de caja de los tiempos.

Se generaron con Python estándar (SVG propio) y se convirtieron a PNG con Firefox sin ventana, sin dependencias nuevas.

## 5. Interpretación

- La **respuesta total**, del envío del marcador al cliente aislado, es de 136 ms de media y 251 ms en el P95. Casi todo es **detección**: Suricata y su escritura del registro EVE, con 117 ms de media. La decisión de la política (~10 ms) y la programación del switch (~4,5 ms) son marginales.
- La variabilidad de la detección (24–250 ms) se debe sobre todo a que el procesador lee `eve.json` por sondeo cada 0,25 s: la espera hasta la siguiente lectura (0–250 ms) domina el intervalo, no la red.
- La **duración efectiva** siempre está entre 0 y 1 s por encima de los 15 s configurados. La causa es de diseño:
  - Open vSwitch retira los flujos con `hard_timeout`, revisando las caducidades con una granularidad de unos 1 s;
  - el controlador revisa las cuarentenas vencidas cada 1 s (`hub.sleep(1)`).

  La interrupción que observa el monitor (media de 15,58 s) lo confirma desde el lado del cliente. **Nunca** se prolongó más allá del segundo siguiente.
- La **recuperación** es de 186 ms de media y menos de 0,42 s en el peor caso. Combina el reaprendizaje L2 del controlador y el periodo del sondeo.
- **Aislamiento selectivo:** en el 100 % de las ejecuciones la gestión siguió disponible y el portal siguió sirviendo al resto de la red. En la navegación ordinaria no hubo alertas ni aislamientos: 0 falsos positivos en 160 peticiones.
- **Coste:** Lab-Centinela usa un 2 % de CPU de media (máximo 4,2 %) y unos 706 MiB de RAM (18 %) durante las ejecuciones.

## 6. Limitaciones

- **Muestra:** n = 20 por condición. Es suficiente para describir el laboratorio, pero no para inferir sobre redes reales; no se calcularon intervalos de confianza.
- **Granularidad de las medidas:**
  - CPU y RAM: una lectura cada ~5 s, así que los picos cortos pueden no aparecer;
  - recuperación: la resolución depende del periodo del sondeo (0,1 s más la latencia);
  - duración: el fin de la cuarentena se registra con una resolución de 1 s.
- **Origen de las marcas:** la detección usa la marca del paquete de Suricata, dentro de Lab-Centinela. La respuesta total usa el reloj de Lab-Centinela desde la orden del marcador, por lo que incluye el envío del agente de Lab-Cliente por la red de gestión (unos pocos ms).
- **Alcance:** un único tipo de evento, el marcador benigno de las reglas locales, con un único equipo en cuarentena (Lab-Cliente) y sin carga de fondo. No se evaluó la eficacia de detección de ataques reales: las reglas ET Open están solo en modo observación.
- **Falsos positivos:** evaluados solo con la navegación del portal académico (20 sesiones). Otros tipos de tráfico podrían disparar reglas ET Open, que no provocan cuarentena por diseño.
- **Laboratorio virtual:** todo corre en un solo anfitrión KVM, así que los tiempos no incluyen enlaces físicos.
- **Intento previo:** hubo un intento anterior, interrumpido tras 8 ejecuciones (7 correctas y 1 rechazada al iniciar porque la API comprobaba una copia en caché del estado del controlador; ya corregido). Se conserva en `evidence/phase12/intento1_descartado_por_arnes/` y **no** forma parte de esta muestra.
