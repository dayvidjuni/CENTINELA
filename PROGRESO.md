# PROGRESO — CENTINELA

## 2026-12-15 — Fases 0, 1 y 2 completadas y verificadas

### Fase 0 · Descargas offline ✅
- Imagen Ubuntu 24.04 cloud verificada (SHA256 + GPG). Node.js v26.15.0 LTS, caché npm,
  wheelhouses del controlador y de la API, reglas ET Open 7.0.3, .deb de las VMs y del anfitrión.
- Evidencia: `evidence/check_offline_fase0.txt` (22 OK, 0 fallos).
- OS-Ken 3.1.1 probado en Python 3.12 (anfitrión y Lab-Centinela): `osken-manager` funciona y
  escucha OpenFlow solo si se carga `os_ken.controller.ofp_handler`.

### Fase 1 · Infraestructura KVM ✅
- Redes libvirt `centinela-mgmt` (NAT→aislada), `centinela-exp-v`, `centinela-exp-c` (L2 aisladas).
- Pool `centinela` con imagen base; discos QCOW2 delta con backing file.
- Todo sin sudo en el anfitrión (libvirtd gestiona bridges y almacenamiento).

### Fase 2 · Aprovisionamiento de VMs ✅
- Lab-Centinela (4 GB/4 vCPU/25 GB), Lab-Victima (2 GB/2/15 GB), Lab-Cliente (2 GB/2/15 GB).
- cloud-init sin errores en las tres; servicios por rol activos (OVS, Nginx, MySQL, SSH, guest agent).
- Comprobado: Víctima y Cliente no se alcanzan por la red de administración (`port isolated`);
  sin Internet en modo aislado; actualizaciones automáticas de APT desactivadas.

### Incidencias resueltas
- `virsh … | grep -q` con `pipefail` daba falsos negativos (SIGPIPE) → salida capturada en variable.
- Redefinir una red libvirt exige su UUID → `net-undefine` + `net-define`.
- Arranque de Centinela de 2 min (wait-online esperaba a `expv0/expc0`) → `optional: true` (9,8 s).
- Suricata de Ubuntu arranca por defecto sobre `eth0` inexistente → deshabilitado hasta la fase 6.

## 2026-12-16 — Fases 3, 4 y 5 completadas y verificadas (sin Internet, sin descargas)

### Fase 3 · Red experimental y Open vSwitch ✅ (11/11)
- `br-exp` en Lab-Centinela: OpenFlow13, fail-mode secure, dpid fijo, in-band deshabilitado,
  ofports fijos (expv0=1, expc0=2, mon0=10), 10.10.0.1 en LOCAL, espejo `mon-exp` → `mon0`.
- Persistente: `centinela-ovs.service` + `ovs-setup.sh` idempotente. Interfaces reales verificadas
  antes de modificar (`evidence/phase3/00_interfaces_previas.txt`).
- Sin controlador ni flujos: Cliente↛Víctima (verificado).

### Fase 4 · Controlador OS-Ken + OpenFlow 1.3 ✅ (10/10)
- App propia `centinela_controller` (red / políticas / estado / API / configuración separados).
- Aprendizaje MAC, Packet-In, flujos por par de MAC con idle 120 s, FlowRemoved, PortStatus,
  estadísticas cada 5 s, eventos JSONL, API de estado local.
- Servicio systemd endurecido (`centinela-ctl`, reinicio automático, nftables 6653/8080 solo lo).
- Comportamiento sin controlador documentado: flujos existentes se mantienen, tráfico nuevo bloqueado.

### Fase 5 · Portal Académico ✅ (23/23)
- FastAPI + SQLAlchemy + MySQL + Nginx en Lab-Victima; 7 tablas, datos ficticios reproducibles.
- scrypt, sesiones con hash, CSRF, validación, límite de intentos, privilegios mínimos MySQL,
  secretos solo en la VM, registros sin secretos, cabeceras de seguridad.
- Solo accesible por la red experimental; túnel por Lab-Cliente para el navegador del anfitrión.
- Interfaz propia (Universidad de Pinoalto, ficticia), responsive, verificada con capturas reales.

### Incidencias resueltas
Ver tabla "Errores encontrados y soluciones" en `docs/PRUEBAS_FASES_3_4_5.md` (10 casos: tap IPv6
del anfitrión, `reload` de Nginx, herencia de `add_header`, carrera `hashchange` al cerrar sesión, …).

## 2026-12-16 — Fases 6, 7 y 8 completadas y verificadas (sin Internet, sin descargas)

### Fase 6 · Suricata ✅ (12/12)
- Espejo verificado antes de configurar (ambos sentidos). Suricata 7.0.3 pasivo SOLO en `mon0`,
  configuración generada desde el yaml de la distro, EVE JSON sin payloads/cuerpos/cookies,
  logrotate, socket de salud, límites de recursos, servicio persistente.
- Reglas locales benignas (SID 9100001/2/3) + 3957 ET Open en observación.

### Fase 7 · Procesamiento de alertas ✅ (11/11 + 23 unitarias)
- Componente `alerts/` independiente: lectura incremental, rotación, truncado, registros incompletos,
  deduplicación SHA-256 transaccional, recuperación tras reinicios, normalización, clasificación,
  SQLite propia en UTC, métricas `estado.json`, presentación en hora de Perú.

### Fase 8 · Motor de políticas y cuarentena ✅ (16/16 + 26 unitarias del controlador)
- `quarantine.py` + `QuarantineAwarePolicy`: DROP prioridad 200 con `hard_timeout`, cookie propia,
  solo Lab-Cliente, identidad IP+MAC+puerto, sin prolongaciones, restauración manual auditada,
  persistencia, reconciliación, recuperación aunque fallen procesador o controlador.
- `scripts/demo_seguridad.sh`: 16/16 comprobaciones; marcador → aislamiento ≈140 ms; recuperación <1,5 s.

### Incidencia grave resuelta
Aislamiento indefinido por un flujo DROP ordinario creado en una carrera durante la aplicación de
la cuarentena. Corregido y cubierto por prueba de regresión (ver `docs/MOTOR_POLITICAS.md`).

## 2026-12-16 — Fases 9, 10 y 11 completadas y verificadas (sin Internet, sin descargas)

### Revisión previa: mediciones del modo paso a paso (observación del usuario)
Confirmado que las pausas del expositor contaminaban recuperación (24,9 s) y aislamiento (55,9 s).
Corregido con un monitor independiente en Lab-Cliente y verificaciones sin pausa; 4 magnitudes
separadas. Automático y paso a paso (pausas 8/20 s) dan ya recuperación 0,06-0,35 s.

### Fase 9 · API REST ✅ (20/20)
FastAPI en Lab-Centinela (127.0.0.1:8090), 15 módulos OpenAPI, sesiones, roles, CSRF, orígenes,
auditoría, paginación/filtros/orden, reportes CSV/JSON, WebSocket. BD de alertas en solo lectura.
Agentes ligeros en Víctima y Cliente (red de gestión, nftables + token).

### Fase 10 · Dashboard ✅ (16/16)
React + TypeScript + Cytoscape + Recharts, identidad propia y logotipo SVG; 9 vistas, topología
interactiva con animación basada en contadores reales y cuarentena visual; modo demostración en el
servidor; capturas reales en 3 resoluciones con 10 defectos visuales corregidos.

### Fase 11 · Métricas ✅ (11/11)
Histórico de 22 series cada 5 s (48 h), sin tasas negativas, tiempos de respuesta y de recuperación
medidos, disponibilidad de servicios; p95 de la API 55 ms.

## 2026-12-16 — Mejora visual y preparación de la exposición (rama `mejoras-visuales`)

- **Respaldo**: commit estable `b444af7` en `main`, etiqueta `estable-fase11`, bundle + tar + dist en
  `~/Escritorio/centinela-respaldos/`. Sin push remoto.
- **Topología isométrica 2.5D** propia (SVG/React) con partículas proporcionales a contadores reales,
  LEDs, cuarentena con candado y temporizador del backend, transición de recuperación; vista clásica conservada.
- **Modo exposición** con 8 etapas confirmadas por el backend, reproducción explicativa señalizada y
  pantalla de resultados medidos.
- **`./centinela.sh`** iniciar/estado/abrir/demo/detener/credenciales/ayuda: arranque en frío verificado (23 s),
  apagado ordenado (7 s), idempotente.
- Revisión visual a 1366×768 y 1920×1080 (`evidence/visual_final/`): corregidos solapamiento de etiquetas de VM,
  lista de etapas cortada a 1366, reloj erróneo del modo exposición (número interpretado como segundos),
  insignia de comprobaciones, rótulo de cuarentena desbordado, avisos tapando los botones de resultados y
  resultados antiguos reapareciendo al abrir la pantalla.
- Pruebas: F9 20/20 · F10 15/15 · F11 11/11 · offline 24 OK · demostraciones reales completas 12/12 (dashboard)
  y 17/17 (terminal) · vista clásica verificada (`dashboard_verificar.py` la usa).

## 2026-12-16 — Fase 12 (pruebas de integración) y validación de la fase 13 ✅

- **Experimento** `fase12-20261216-232258`: 20 cuarentenas secuenciales de 15 s (marcador benigno) → 20/20;
  detección 117,5 ms, respuesta total 135,7 ms (P95 251), OpenFlow 4,5 ms, duración efectiva 15,62 s
  (granularidad de 1 s de OVS/controlador), recuperación 185,8 ms (P95 408); gestión y portal disponibles 100 %;
  CPU de Lab-Centinela 2 %, RAM 706 MiB. Navegación ordinaria 20/20 (160 peticiones), 0 alertas, 0 aislamientos.
  Estadística (media, mediana, mín, máx, desv., P95) y 5 gráficas SVG/PNG generadas offline.
- **Incidencia**: el primer intento reveló un 409 al lanzar una demo justo tras otra (la API usaba estado en
  caché del controlador). Corregido en `demo.py`; intento conservado aparte y experimento repetido completo.
- **Automatización**: `scripts/validar_automatizacion.sh` 10/10 (apagado 6,4 s, arranque en frío 20,6 s,
  idempotencia, dashboard, portal, demo 17/17, recuperación, sin Internet).
- **Visual**: etiquetas mayores en el modo exposición, avisos sin tapar indicadores, servidores visibles en cuarentena.
- Regresión F9 20/20 · F10 15/15 · F11 11/11. Duración restaurada a 30 s.

## 2026-12-17 — Fase 14: informe académico final ✅

- `ENTREGA_FINAL/Informe_CENTINELA.docx` y `.pdf` (41 páginas, APA 7: Times New Roman 12, interlineado doble, márgenes 2,54 cm,
  índice automático + índices de figuras y tablas, 20 figuras, 10 tablas, 12 referencias verificadas por DOI/URL).
- Portada según el formato institucional de referencia; curso Administración de Sistemas de Comunicación de Datos;
  docente Ing. Ubaldo Allca Mamani.
- Cifras experimentales leídas directamente de `evidence/phase12/`; diagramas propios de arquitectura y flujo (SVG → PNG).
- Generado solo con herramientas locales (OOXML propio + LibreOffice/UNO para índices y PDF); DOCX y PDF verificados
  como idénticos (re-conversión independiente: 41 páginas, texto idéntico).
