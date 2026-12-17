# ESTADO ACTUAL — 2026-12-16

**Fases completadas y verificadas:** 0 a 11. **Siguiente:** fase 12 (pruebas de integración) — solo con orden del usuario.
**Modo de red:** administración **aislada** (sin Internet, sin NAT). El usuario trabaja con datos móviles.
**Preparado para offline:** sí (`scripts/check_offline.sh`: 24 OK, 0 avisos, 0 fallos).

## Abrir CENTINELA
```bash
scripts/dashboard.sh start          # → http://127.0.0.1:8090/
scripts/dashboard.sh credenciales   # admin (acciones) / observador (solo lectura)
scripts/portal_tunnel.sh start      # portal académico → http://127.0.0.1:8088/
```

| Equipo | Servicios (todos activos y habilitados) |
|---|---|
| Lab-Centinela | openvswitch-switch, centinela-ovs, centinela-controller, centinela-suricata, centinela-alerts, **centinela-api** (127.0.0.1:8090) |
| Lab-Victima | nginx, mysql, portal-academico, **centinela-agent** (192.168.150.20:9110) |
| Lab-Cliente | ssh, **centinela-agent** (192.168.150.30:9110, marcadores benignos) |

Sin cuarentenas activas; duración configurada 30 s.

## Pruebas (última ejecución)
F3 11/11 · F4 9/9 · F5 23/23 · F6 11/11 · F7 11/11 · F8 16/16 · **F9 20/20 · F10 16/16 · F11 11/11** ·
unitarias 9 (API) + 26 (controlador) + 23 (procesador) + 5 (portal). Detalle: `docs/PRUEBAS_FASES_9_10_11.md`.

## Pendiente que requiere al usuario
- Nada.

## Limitaciones conocidas
- La API no reinicia servicios ni cambia la duración de cuarentena desde el panel (solo lectura de esa
  configuración); se cambia con `scripts/cuarentena.sh duracion N`.
- Las cuarentenas anteriores al monitor de recuperación aparecen como «no medida».
- El modo demostración usa la duración configurada; sin selector en el panel.
- Sin TLS (laboratorio local por túnel SSH); cookies sin `Secure`.
- Relojes de las VMs sin NTP: `scripts/sync_clocks.sh` antes de medir tiempos entre VMs con el script de terminal
  (el dashboard mide con el reloj de Lab-Centinela y no lo necesita).
- Bundle JS de 1,2 MB (un único fichero; carga local instantánea).
- Recreación completa de VMs desde el repo APT local aún no probada.
