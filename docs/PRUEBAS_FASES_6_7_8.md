# Pruebas de las fases 6, 7 y 8

Todas sobre las VMs reales, sin Internet, en serie (nunca simultáneas). Al terminar, el laboratorio
queda sin cuarentenas y con la duración configurada original. Ninguna evidencia contiene
contraseñas, tokens ni claves (comprobado buscando los secretos reales: 0 coincidencias).

## Resultado final (2026-12-16)

| Batería | Comando | Resultado | Resumen |
|---|---|---|---|
| Fase 6 — Suricata | `scripts/test_fase6.sh --reboot` | **12/12** | `evidence/phase6/resumen_pruebas.txt` |
| Fase 7 — procesador de alertas | `scripts/test_fase7.sh` | **11/11** | `evidence/phase7/resumen_pruebas.txt` |
| Fase 8 — políticas y cuarentena | `scripts/test_fase8.sh --reboot` | **16/16** | `evidence/phase8/resumen_pruebas.txt` |
| Demostración | `scripts/demo_seguridad.sh` | **16/16** comprobaciones | `evidence/phase8/demo_seguridad_final.txt` |
| Unitarias procesador | `pytest alerts/tests` (anfitrión y VM) | 23/23 + 23/23 | — |
| Unitarias controlador | `pytest controller/tests` | 26/26 | — |
| Unitarias portal | `pytest academic-app/tests` | 5/5 | — |
| **Regresión** fase 3 | `scripts/test_fase3.sh` | 11/11 | — |
| **Regresión** fase 4 | `scripts/test_fase4.sh --reboot` | 10/10 | — |
| **Regresión** fase 5 | `scripts/test_fase5.sh --reboot` | 23/23 | — |
| Preparación offline | `scripts/check_offline.sh` | 24 OK, 0 avisos, 0 fallos | `evidence/check_offline_fase8.txt` |

## Cobertura de los requisitos

| Requisito | Dónde se prueba |
|---|---|
| Suricata funcionando, solo `mon0`, tráfico real recibido | F6 1-3 |
| eve.json, detección de los tres marcadores | F6 4-5 |
| Navegación normal (incluido login) sin alertas ni cuarentenas | F6 6 |
| Sin contraseñas/cookies/cuerpos en los registros | F6 7 |
| Rotación de registros | F6 8 (sensor), F7 8 (procesador), unitarias |
| Salud, estadísticas y recursos del sensor | F6 9-10 |
| JSON válido, incompleto e inválido | unitarias (`test_json_valido_invalido_e_incompleto`) |
| Eventos duplicados | F7 7 (relectura forzada real), unitarias |
| Clasificación de severidad | F7 4-5, unitarias |
| Persistencia de eventos y reinicio del procesador | F7 6, F8 15 |
| Cuarentena temporal, precedencia y expiración automática | F8 2-5 |
| Evento repetido sin prolongar | F8 6 |
| Restauración manual autorizada y auditada | F8 7 |
| Protección de administración, Víctima, Centinela, anfitrión | F8 4, 8 |
| Identidad (no basta la IP), token, duración máxima | F8 9, unitarias |
| Reinicio del controlador durante una cuarentena | F8 10 |
| Reconciliación política ↔ switch | F8 11 |
| Recuperación tras fallos (procesador caído, controlador caído) | F8 12-13 |
| Demo interrumpida no deja aislado al cliente | F8 14 |
| Reinicio de Lab-Centinela en plena cuarentena | F8 15 |
| Persistencia del sensor tras reinicio | F6 11 |
| Funcionamiento offline | F6 12, F7 11, F8 16 |
| Sin regresiones en fases 3-5 | baterías de regresión |

## Tiempos medidos (24 cuarentenas reales)

| Medida | Valor |
|---|---|
| Evento detectado → política aplicada | media 148 ms, mediana 133 ms (mín. 33, máx. 258) |
| Aplicación OpenFlow con barrera | 1-4 ms |
| Envío del marcador → aislamiento (demo final) | 142 ms |
| Expiración → portal accesible de nuevo | 0,7-1,4 s (incluye sondeo de 0,5 s + SSH) |

## Problemas encontrados y soluciones

| Problema | Causa | Solución |
|---|---|---|
| **Cliente aislado indefinidamente tras una cuarentena** (fallo real) | Un Packet-In del cliente entre el borrado del reenvío y la instalación del DROP se convertía en un flujo DROP de prioridad 20 con `idle_timeout` que sus reintentos renovaban | Decisiones de cuarentena con `install_flow=False`; DROP 200 instalados antes de borrar el reenvío; purga de flujos del equipo al terminar; prueba de regresión y prueba con tráfico continuo |
| Mediciones entre VMs incoherentes y fallo en la demo | Relojes de las VMs 0,5-1,4 s por detrás (sin NTP offline; qemu-ga sin `guest-set-time`) | `scripts/sync_clocks.sh` (SSH persistente, punto medio) → ±10 ms; la demo toma referencias del reloj de Centinela |
| `suricata -T … -q` fallaba | En Suricata `-q` es nfqueue, no "silencioso" | Opción eliminada |
| Prueba de marcadores sin resultados | `eve.json` usa hora local (−0500) y se comparaba con UTC | Referencia en hora local para EVE y UTC para la BD |
| "Evento repetido" no reproducible | Un cliente ya aislado no puede completar TCP para reenviar el marcador | Prueba realista: dos marcadores por la misma conexión antes de que el aislamiento surta efecto |
| Decimales con coma | Locale es_PE en el anfitrión | `LC_NUMERIC=C` / `LC_ALL=C` en los cálculos |
| Baterías con reinicio "sin resultado" | En zsh `scripts/$t` no separa argumentos | Ejecución mediante `bash -c` |
| Otros ajustes de los scripts de prueba | Patrones (`→ HTTP 200`, `T` de "CENTINELA") | Patrones corregidos |
