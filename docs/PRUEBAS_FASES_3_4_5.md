# Pruebas de las fases 3, 4 y 5

Todas las pruebas se ejecutan sobre las VMs reales y sin Internet; cada una guarda su salida
en `evidence/phaseN/`. Ninguna evidencia contiene contraseñas, claves privadas ni tokens
(comprobado buscando los secretos reales de la VM: 0 coincidencias).

| Batería | Comando | Resultado final (2026-12-16) | Resumen |
|---|---|---|---|
| Fase 3 — OVS sin controlador | `scripts/test_fase3.sh` | **11/11** | `evidence/phase3/02_fail_secure_sin_controlador.txt` |
| Fase 4 — controlador | `scripts/test_fase4.sh --reboot` | **10/10** | `evidence/phase4/resumen_pruebas.txt` |
| Fase 5 — portal | `scripts/test_fase5.sh --reboot` | **23/23** | `evidence/phase5/resumen_pruebas.txt` |
| Unitarias controlador | `.venv-controller/bin/python -m pytest controller/tests -q` | 5/5 | — |
| Unitarias portal | `.venv-api/bin/python -m pytest academic-app/tests -q` | 5/5 | — |
| Preparación offline | `scripts/check_offline.sh` | 23 OK, 1 aviso (reglas locales, fase 6), 0 fallos | `evidence/check_offline_fase5.txt` |

## Fase 3 (11 comprobaciones)
fail-mode secure · solo OpenFlow13 · in-band deshabilitado · ofports fijos · espejo `mon-exp`→`mon0`
· `br-exp` 10.10.0.1/24 · controlador desconectado · tabla vacía · Cliente↛Víctima ·
Víctima↛Cliente · Cliente↛Centinela. Persistencia: la batería se volvió a pasar tras reiniciar
Lab-Centinela. Espejo verificado con tcpdump (`03_espejo_mon0.txt`).

## Fase 4 (10 pruebas obligatorias)
| # | Prueba | Evidencia |
|---|---|---|
| 1 | Conexión switch↔controlador | `01_conexion_switch.txt` |
| 2 | Negociación OpenFlow 1.3 (0x04; OF1.0 rechazado) | `02_negociacion_of13.txt` |
| 3 | Conectividad Cliente↔Víctima (ICMP 0 % pérdida, HTTP 200) | `03_conectividad.txt` |
| 4 | Aprendizaje MAC (Víctima→puerto 1, Cliente→puerto 2) | `04_aprendizaje_mac.txt` |
| 5 | Instalación de flujos (cookie 0xce4710, prioridad 10) | `05_flujos.txt` |
| 6 | Incremento de contadores (flujo +20 paquetes con 20 pings) | `06_contadores.txt` |
| 7 | Aislamiento de administración y del controlador | `07_aislamiento_mgmt.txt` |
| 8 | Sin controlador y recuperación tras reiniciarlo | `08_recuperacion_controlador.txt` |
| 9 | Persistencia tras reiniciar Lab-Centinela (arranque en ~10 s) | `09_persistencia_reinicio.txt` |
| 10 | Funcionamiento sin Internet | `10_sin_internet.txt` |

Además: estado completo de la red (`11_estado_red.txt`) y hallazgo de las tap IPv6 (`12_hallazgo_tap_ipv6.txt`).

## Fase 5 (23 pruebas)
Servicios y puertos · acceso desde Lab-Cliente · cabeceras de seguridad · contraseña incorrecta
(401) · inyección rechazada (422 sin eco) · CSRF (403) · rutas protegidas (401) · login y cookie
segura · perfil · cursos · calificaciones · horario · panel · cierre de sesión · límite de
intentos (401×5 → 429) · datos reales en MySQL · hashes scrypt · privilegios mínimos (UPDATE y
DROP denegados) · portal solo por red experimental · tráfico HTTP por OpenFlow y espejo ·
registros sin secretos · persistencia tras reiniciar Lab-Victima · sin Internet.
Capturas reales con Firefox sin ventana: `evidence/phase5/capturas/`.

## Errores encontrados y soluciones

| Problema | Causa | Solución |
|---|---|---|
| Comprobación "solo OpenFlow13" fallaba | El script esperaba comillas que OVS no muestra | Patrón corregido (el valor real era correcto) |
| "controlador desconectado" fallaba justo tras detenerlo | OVS actualiza `is_connected` con retardo | Las pruebas esperan a que OVS registre el cambio |
| Conectividad marcada como fallo con 0 % de pérdida | El parser leía 12 líneas y el resumen de ping está en la 14 | Parser por secciones |
| MAC `fe:54:00:…` aprendidas en la red experimental | Las tap del anfitrión emiten tramas IPv6 al levantarse | Regla OpenFlow de descarte `drop_src_macs` (prioridad 90) |
| Nginx seguía en `0.0.0.0:80` tras desplegar | `reload` no reabre sockets al cambiar `listen` | El instalador usa `restart` |
| Faltaban cabeceras de seguridad en `/` | En Nginx, un `add_header` en `location` anula los del `server` | `expires -1` en lugar de `add_header` |
| Prueba de límite de intentos con códigos "pegados" | Falta de salto de línea en la salida de curl | Corrección del script de prueba |
| Captura en blanco de la portada | Ambas vistas ocultas hasta que el JS comprobaba la sesión | El formulario de acceso es visible desde el inicio |
| Tras cerrar sesión aparecía "Tu sesión ha finalizado" en rojo | `location.hash=""` disparaba `hashchange` y una petición sin sesión | `history.replaceState` + no navegar sin sesión; mensaje informativo verde |
| Fallo puntual de la prueba 1 de fase 4 | Se ejecutó mientras el controlador reconectaba tras la fase 3 | Espera inicial a que el controlador esté conectado |
