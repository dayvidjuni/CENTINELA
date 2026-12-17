# Pruebas de las fases 9, 10 y 11

Todas sobre la infraestructura real, sin Internet, ejecutadas en serie. Ninguna evidencia, documento,
script o bundle contiene contraseñas ni tokens reales (comprobado buscando los secretos: 0 coincidencias).

## Resultado final (2026-12-16)

| Batería | Comando | Resultado |
|---|---|---|
| Fase 9 — API REST | `scripts/test_fase9.sh` | **20/20** |
| Fase 10 — dashboard | `scripts/test_fase10.sh` | **16/16** (incluye 33 capturas) |
| Fase 11 — métricas | `scripts/test_fase11.sh` | **11/11** |
| Unitarias API | `.venv-api/bin/python -m pytest backend/tests` | 9/9 |
| Regresión fases 3-8 | `test_fase3…8` (5 y 8 con reinicio) | 11 · 9 · 23 · 11 · 11 · 16 — 0 fallos |
| Reinicio de Lab-Cliente | agente y nftables tras arranque | correcto (`evidence/phase9/04_reinicio_cliente.txt`) |
| Preparación offline | `scripts/check_offline.sh` | 24 OK, 0 avisos, 0 fallos |

## Fase 9 (evidence/phase9/)
0 unitarias · 1 rutas exigen sesión · 2 contraseña incorrecta · 3 origen ajeno en login · 4 validación
sin eco · 5 cookie HttpOnly/SameSite · 6 CSRF y origen en escrituras · 7 roles · 8 validación y solo
acciones predefinidas · 9 paginación/filtros/orden · 10 datos reales de las 3 VMs · 11 reportes con
metadatos · 12 OpenAPI con 15 módulos · 13 auditoría · 14 sin secretos en respuestas · 15 WebSocket
autenticado (sin cookie u origen ajeno → rechazado) · 16 cierre de sesión · 17 API e interfaces
privadas solo locales · 18 la API no puede escribir en la BD del procesador · 19 sin Internet.

## Fase 10 (evidence/phase10/)
1 compilación offline reproducible (`npm ci --offline` en directorio limpio, 0 CDN) · 2 capturas en
3 resoluciones · 3.1-3.11 interfaz real en Firefox: error de acceso, resumen con datos reales,
topología (3 VMs + servicios), teclado y menú plegable, **cuarentena persistente al recargar**
(30 → 24 s, sin reinicio ni ampliación), topología con «EN CUARENTENA», panel disponible durante la
cuarentena, recuperación reflejada, **reconexión en 0,9 s** tras reiniciar la API, exportación e
imprimible, rol observador sin acciones · 4 demo **paso a paso** con pausas de 8 s: interrupción
30,6 s, recuperación 325 ms · 5 sin demos simultáneas (409) · 6 sin Internet.

## Fase 11 (evidence/phase11/)
1 intervalos 5 min/15 min/1 h/24 h · 2 22 series reales · 3 **0 tasas negativas** tras reiniciar los
contadores de Suricata · 4 CPU/RAM de las 3 VMs · 5 disponibilidad de 16 servicios/equipos ·
6 alertas por severidad = recuento de `/alertas` · 7 tiempos de respuesta y recuperación medidos ·
8 «no medida» para cuarentenas antiguas (sin inventar) · 9 retención 48 h · 10 p95 API 55 ms · 11 sin Internet.

## Capturas (evidence/phase10/screenshots/)
`{1366x768,1600x900,1920x1080}_NN_*.png`: acceso, resumen, topología, dispositivos, alertas, detalle
de incidente, cuarentenas, métricas, historial, demostración, reportes. Cuarentena real:
`cuarentena_1600x900_*.png` y `func_01/02_*.png`; recuperación: `recuperacion_1600x900_*.png` y
`func_03_recuperacion.png`; imprimible: `func_04_imprimible.png`.

## Problemas encontrados y soluciones

| Problema | Causa | Solución |
|---|---|---|
| Mediciones del modo paso a paso contaminadas (24,9 s) | se medía con el momento en que el expositor pulsaba Enter | monitor independiente en Lab-Cliente; verificaciones sin pausa; 4 magnitudes separadas |
| Demo del dashboard «fallida» en el aislamiento | agente de Lab-Cliente sin redesplegar (sondeo de 2 s ≥ timeout de 2 s del monitor) | redespliegue; sondeo 0,3/0,5 s; timeout cliente 3 s |
| Muchas peticiones/s al controlador y una línea de log por cada una | sondeos frecuentes y log WSGI de eventlet | sondeos a 0,4-0,5 s; `log_output=False` |
| Eventos `flow_installed` repetidos y puerto `4294967294` | ráfagas antes de aplicar el flujo; puerto LOCAL sin nombre | un evento por par cada 2 s; «LOCAL (Centinela)» |
| Glob `sudo chmod …/*` falló | se expande sin permisos | `sudo find -exec` |
| Defectos visuales (10) | detectados en capturas reales | ver `docs/DASHBOARD.md` |
| Prueba 5 de interfaz fallaba | leía el aviso antes de que llegara por WebSocket | espera explícita (≤ 5 s) |
