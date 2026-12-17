# CLAUDE.md — Contexto permanente del proyecto CENTINELA

Responder siempre en español. Directorio del proyecto: `~/Escritorio/FINAL ADMIN`.
Antes de trabajar, leer `ESTADO_ACTUAL.md` y `PROGRESO.md`. Fases 0-14 completadas (2026-12-17). Informe final en `ENTREGA_FINAL/` (generador `docs/informe/generar_informe.py`).

## 1. Objetivo

CENTINELA es un proyecto universitario de administración de redes y seguridad defensiva:
un laboratorio virtualizado SDN capaz de:

- administrar una red virtual mediante OpenFlow 1.3 (OS-Ken + Open vSwitch);
- monitorizar el tráfico y detectar eventos con Suricata;
- procesar alertas automáticamente y aplicar aislamiento temporal;
- restaurar la conectividad de equipos autorizados;
- registrar eventos y métricas, y visualizar topología y estado;
- administrarse mediante API REST y panel web;
- demostrarse con pruebas controladas **benignas**.

Debe ser real, reproducible, demostrable en una exposición y **funcionar sin Internet**.

## 2. Restricciones del anfitrión (no negociables)

- Linux Mint 22.2 (base Ubuntu 24.04), i5-12450H, 23 GiB RAM, SSD externo WD SN810 (sda2, ~406 GiB libres).
- **No** modificar el disco interno Kingston (Windows), arranque, BIOS, kernel ni velocidad USB.
- **No** modificar Miniconda base. `python3` del PATH es Miniconda: usar `/usr/bin/python3.12` y los venv del proyecto.
- **No** reinstalar herramientas existentes. **No** actualización general del SO.
- `sudo` requiere contraseña: nunca pedirla por chat, no modificar sudoers, no dar permisos permanentes.
  Lo que necesite root va en un script revisable (`scripts/host_sudo_*.sh`) que ejecuta el usuario.
- No conectar la red experimental a interfaces físicas ni modificar interfaces físicas.
- No ejecutar comandos destructivos ni borrar archivos ajenos al proyecto.
- Scripts automatizados, idempotentes y reutilizables. Probar tras cada fase; no declarar nada
  completado sin verificarlo. Actualizar `PROGRESO.md` y `ESTADO_ACTUAL.md` tras cada fase.
- Sin CDN, sin Google Fonts remotas, sin modelos de IA, sin recursos innecesarios.

## 3. Infraestructura (exclusivamente KVM/QEMU/libvirt/virt-install/cloud-init)

Imagen base única: Ubuntu Server 24.04 cloud image AMD64 (`offline/images/`, solo lectura,
verificada SHA256 + GPG). Discos QCOW2 delta con backing file en el pool libvirt `centinela`
(`/var/lib/libvirt/images/centinela`, gestionado por libvirtd sin sudo).

| VM | RAM | vCPU | Disco | mgmt | experimental | Funciones |
|---|---|---|---|---|---|---|
| Lab-Centinela | 4096 | 4 | 25 GB | 192.168.150.10 | br-exp (OVS) 10.10.0.1 | OS-Ken, OVS, Suricata, alertas, API, panel, políticas, registro |
| Lab-Victima | 2048 | 2 | 15 GB | 192.168.150.20 | 10.10.0.10 | App académica, Nginx, MySQL, servicios internos, disponibilidad |
| Lab-Cliente | 2048 | 2 | 15 GB | 192.168.150.30 | 10.10.0.20 | Cliente, tráfico legítimo, conectividad, validar aislamiento/recuperación |

Usuario en VMs: `centinela` (clave `infrastructure/secrets/id_ed25519`, sudo sin contraseña dentro de la VM;
contraseña de consola en `infrastructure/secrets/console_password`).
Acceso: `ssh -F infrastructure/ssh_config lab-centinela`.

## 4. Arquitectura de red (decisión tomada)

- `centinela-mgmt` (virbr-cmgmt, 192.168.150.0/24): administración. NAT **temporal** solo para
  aprovisionar; `infrastructure/01_networks.sh --offline` la deja aislada. Las NIC mgmt de Víctima y
  Cliente usan `<port isolated='yes'/>` → no pueden hablar entre sí por mgmt (evita eludir la SDN).
- `centinela-exp-v` / `centinela-exp-c`: redes libvirt L2 aisladas sin IP en el anfitrión; enlaces
  punto a punto Víctima↔Centinela y Cliente↔Centinela.
- Dentro de Lab-Centinela: OVS `br-exp` con uplinks `expv0`/`expc0`, `fail-mode=secure`,
  OpenFlow13, controlador OS-Ken en `tcp:127.0.0.1:6653`. Suricata escucha el tráfico experimental
  (espejo OVS / af-packet) dentro de la VM. El OVS y Suricata del anfitrión **no** se usan.
- Nombres de interfaz fijados por MAC en netplan: `mgmt0`, `exp0`, `expv0`, `expc0`.

## 5. Software

- Controlador: venv propio, `os-ken==3.1.1` (último con `osken-manager`). En PyPI **no** trae
  `simple_switch_13`: escribir la app propia y pasar `os_ken.controller.ofp_handler` explícitamente
  a `osken-manager` o no escucha el puerto OpenFlow.
- API: venv separado (FastAPI, Uvicorn, Pydantic, SQLAlchemy, PyMySQL, Requests, HTTPX, WebSockets,
  Psutil, PyYAML, python-dotenv, Pytest). Versiones fijadas en `*/requirements.lock`.
- Wheelhouses offline: `offline/wheels/{controller,api}` (incluye wheel de `ovs` compilado).
  Las VMs usan Python 3.12.3 igual que el anfitrión → wheels compatibles.
- Frontend: React + Vite + TypeScript + lucide-react + recharts + cytoscape + @fontsource (local).
  Node LTS local en `.tools/node` (desde `offline/node`), caché npm en `offline/npm/cache`
  (`frontend/.npmrc`). Se compila en el anfitrión y se sirve estático desde Lab-Centinela.
- Suricata 7.0.3 de Ubuntu dentro de Lab-Centinela; reglas ET Open 7.0.3 en `offline/rules/` +
  reglas locales propias para pruebas benignas.
- Paquetes .deb de las VMs: cacheados en cada VM (`Keep-Downloaded-Packages`) y copiados a
  `offline/deb/vm/<rol>/`.

## 6. Fases

0. Descargas offline (prioridad absoluta) · 1. Infraestructura KVM · 2. Aprovisionamiento VMs ·
3. Redes y OVS · 4. OS-Ken y OpenFlow 1.3 · 5. App académica y MySQL · 6. Suricata ·
7. Procesamiento de alertas · 8. Aislamiento automático y recuperación · 9. API REST ·
10. Dashboard y topología · 11. Métricas y registros · 12. Pruebas de integración ·
13. Automatización inicio/parada/demo · 14. Documentación y evidencias.

## 7. Estructura

`docs/ infrastructure/ cloud-init/ controller/ backend/ frontend/ academic-app/ suricata/
scripts/ tests/ evidence/ offline/{images,deb,wheels,npm,node,rules,checksums}`.
Git excluye imágenes, discos, cachés, credenciales, venvs y archivos pesados (`.gitignore`).

## 8. Componentes implementados (fases 3-5)

- **OVS** (Lab-Centinela): `controller/ovs/ovs-setup.sh` + `centinela-ovs.service`; `br-exp` OF13,
  fail-mode secure, dpid 1, ofports expv0=1/expc0=2/mon0=10, LOCAL 10.10.0.1, espejo `mon-exp`→`mon0`.
- **Controlador**: paquete `controller/centinela_controller/` (app.py red · policy.py · state.py ·
  rest.py · config.py), config `/etc/centinela/controller.yaml`, servicio `centinela-controller`
  (usuario `centinela-ctl`), API de estado solo `127.0.0.1:8080`, nftables `inet centinela_ctl`.
  Flujos: cookie `0xce4710`; prioridades 0 table-miss, 10 aprendidos, 90 descarte `fe:54:00:*`
  (tap del anfitrión), 100 descarte entrada `mon0`. Políticas extensibles para fases 7-8.
- **Portal Académico** (Lab-Victima): `academic-app/` → `/opt/portal`; Nginx solo `10.10.0.10:80`,
  FastAPI `127.0.0.1:8000` (servicio `portal-academico`, usuario `portal`), MySQL `portal_academico`
  solo local; usuarios MySQL `portal_admin` (migración) y `portal_app` (mínimos). Secretos solo en la VM
  (`/etc/portal-academico/*.env`). Usuarios demo ficticios con contraseña `Pinoalto2026`.
- **Navegador del anfitrión**: `scripts/portal_tunnel.sh` (SSH a Lab-Cliente → 10.10.0.10:80 por la red
  experimental). Nunca exponer el portal por la red de administración.

## 8b. Componentes implementados (fases 6-8)

- **Suricata** (Lab-Centinela): `suricata/` → `/etc/suricata/centinela.yaml` (generado desde el yaml de
  la distro por `build_config.py`), servicio `centinela-suricata` (af-packet SOLO `mon0`, EVE JSON en
  `/var/log/suricata/centinela/eve.json`, logrotate, MemoryMax 1200M). Instancia por defecto `suricata`
  enmascarada. Reglas: `local.rules` (SID 9100001 info, 9100002 advertencia, 9100003 cuarentena; ruta
  `/centinela-demo/<tipo>` + cabecera `X-Centinela-Demo`) + 3957 ET Open solo observación.
- **Procesador de alertas**: `alerts/centinela_alerts/` → `/opt/centinela/alerts`, venv `/opt/centinela/venv-alerts`,
  servicio `centinela-alerts` (root sin capacidades), config `/etc/centinela/alerts.yaml`, SQLite
  `/var/lib/centinela/alerts/centinela-seguridad.db` (UTC), métricas `estado.json`. No actúa sobre eventos >120 s.
- **Cuarentena** (controlador): `quarantine.py` + `QuarantineAwarePolicy`; flujos DROP prioridad 200,
  cookie `0xce4711`, `hard_timeout` = duración (15/30/60/120, máx 120); solo `lab-cliente` (inventario en
  controller.yaml); identidad IP+MAC+puerto; estado `/var/lib/centinela/controller/quarantines.json`;
  API POST con token `/etc/centinela/controller-api.token` (generado en la VM).
- Ruta Nginx `/centinela-demo/` en el portal (respuesta fija). Indicador de disponibilidad del portal cada 5 s.

## 8c. Componentes implementados (fases 9-11)

- **API** `backend/centinela_api/` → `/opt/centinela/api`, venv `/opt/centinela/venv-api`, servicio
  `centinela-api` (usuario `centinela-api`, grupo extra `centinela-ctl` para el token), **127.0.0.1:8090**,
  config `/etc/centinela/api.yaml`, BD propia `/var/lib/centinela/api/centinela-api.db` (sesiones, auditoría,
  métricas 48 h, recuperaciones, demostraciones). Lee la BD de alertas en **modo solo lectura** (dir
  `/var/lib/centinela/alerts` grupo `centinela-api` 2750 + `UMask=0027` en centinela-alerts).
- **Agentes** `agent/centinela_agent.py` (stdlib) en Víctima y Cliente: `192.168.150.x:9110`, solo desde
  192.168.150.10 (nftables + token `/etc/centinela/agent.token`); el de Cliente envía los marcadores
  benignos fijos y sondea el portal (red experimental).
- **Dashboard** `frontend/` (React+TS+Vite+Cytoscape+Recharts+lucide, fuentes locales) compilado con
  `scripts/build_frontend.sh` y servido por la API desde `/opt/centinela/dashboard`.
- **Acceso**: `scripts/dashboard.sh start|stop|status|credenciales|abrir` (túnel SSH por la red de gestión a
  Lab-Centinela). Credenciales en `infrastructure/secrets/dashboard_{admin,observador}.password` (solo hash en la VM).
- Demostraciones del dashboard en el servidor (`demo.py`), con monitor independiente: las pausas no afectan
  a las mediciones. Monitor de recuperación de la API para todas las cuarentenas.

## 8d. Mejoras visuales (estable: tag `estable-fase13`; versión previa: tag `estable-fase11`)

- `./centinela.sh iniciar|estado|abrir|demo|detener|credenciales` (control central idempotente).
- Topología isométrica `frontend/src/topology/Isometrica.tsx` (por defecto) + selector `VistaTopologia.tsx`;
  la clásica Cytoscape expone `window.__centinelaTopologia` (usado por `dashboard_verificar.py`, que fija la clásica).
- Modo exposición `#/exposicion` (`pages/Exposicion.tsx`). Capturas: `scripts/exposicion_capturas.py`.
- Guía: `docs/GUIA_EXPOSICION.md`.

## 9. Restricción de Internet (desde 2026-12-16)

El usuario trabaja con datos móviles: **no** `apt update`, **no** descargas, **no** NAT, **no**
`npm install` remoto. Usar `offline/`, `pip --no-index`, `npm ci --offline`. Si algo fuese
imprescindible, informar nombre, motivo y tamaño antes de descargarlo.

## 10. Lecciones técnicas (no repetir)

- Nginx: cambiar `listen` exige `restart` (no `reload`); un `add_header` en `location` anula los del `server`.
- OVS actualiza `is_connected` con retardo: las pruebas deben esperar el cambio de estado.
- Las tap del anfitrión (`fe:54:00:*`) emiten IPv6 al levantarse → regla OpenFlow de descarte.
- En zsh no usar `source scripts/lib.sh` (usa `BASH_SOURCE`): ejecutar con bash. En zsh tampoco
  `scripts/$t` con argumentos dentro de `$t` (no separa palabras): usar `bash -c`.
- Una decisión DROP de cuarentena NUNCA debe convertirse en flujo con idle_timeout (se renovaría con los
  reintentos del cliente → aislamiento indefinido). Instalar los DROP 200 ANTES de borrar el reenvío.
- Relojes de las VMs derivan ~1 s (sin NTP offline; qemu-ga no admite guest-set-time): `scripts/sync_clocks.sh`.
- Suricata `-q` es nfqueue (no "quiet"). `eve.json` usa hora local (-0500); la BD de seguridad, UTC.
- El anfitrión usa coma decimal (es_PE): `LC_NUMERIC=C` en scripts que calculan con awk/bc.
- Tras cambiar código del agente hay que REDESPLEGARLO (`deploy_agents.sh`): un agente antiguo con timeouts
  largos hizo fallar la demo del dashboard. Timeouts de sondeo: agente 0,3/0,5 s, cliente HTTP 3 s.
- Medir tiempos con monitores independientes, nunca con el momento en que el expositor pulsa Enter.
- `sudo chmod dir/*` desde un usuario sin permisos falla (el glob se expande antes): usar `sudo find -exec`.
- FastAPI sin Swagger UI (CDN): OpenAPI en `/api/v1/openapi.json` con sesión.
- `format.hora(n)` interpreta un número como segundos epoch: pasar `new Date(ms)` para relojes.
- `.expo` (z-index 20) crea contexto de apilamiento: los avisos (z 60) quedan encima de sus modales.
- Comprobaciones de estado previas a actuar (p. ej. «hay cuarentena activa») deben consultar el controlador
  en ese momento, no la copia del bucle en vivo de la API (desfase ~1 s → 409 espurio entre demos seguidas).

## 11. Scripts clave

- `scripts/download_assets.sh` — descargas reanudables y verificadas.
- `infrastructure/01_networks.sh [--offline]`, `02_storage.sh`, `03_vms.sh [--render]`.
- `scripts/check_offline.sh` — verificación real de preparación offline.
- `scripts/lab_network_mode.sh offline|online|status` — modo de la red de administración.
- `scripts/deploy_ovs.sh`, `deploy_controller.sh`, `deploy_portal.sh`, `init_portal_db.sh [--reset]`.
- `scripts/net_status.sh`, `scripts/logs.sh`, `scripts/portal_tunnel.sh`, `scripts/portal_capturas.py`.
- Pruebas: `scripts/test_fase3.sh`, `test_fase4.sh [--reboot]`, `test_fase5.sh [--reboot]`,
  `test_fase6.sh [--reboot]`, `test_fase7.sh`, `test_fase8.sh [--reboot]` (librería `lib_test.sh`).
- Plataforma: `deploy_agents.sh`, `build_frontend.sh`, `deploy_api.sh`, `dashboard.sh`, `api_cli.py`,
  `dashboard_capturas.py`, `dashboard_verificar.py`; pruebas `test_fase9.sh`, `test_fase10.sh`, `test_fase11.sh`.
- Seguridad: `deploy_suricata.sh`, `deploy_alerts.sh`, `security_status.sh`, `alertas.sh`,
  `generar_evento.sh`, `cuarentena.sh estado|restaurar|duracion`, `sync_clocks.sh`, `demo_seguridad.sh`.
- Fase 12-13: `experimento_fase12.py` (20 cuarentenas + navegación), `analisis_fase12.py` (estadística + gráficas
  SVG/PNG offline), `validar_automatizacion.sh` (centinela.sh de extremo a extremo), `exposicion_capturas.py`.
