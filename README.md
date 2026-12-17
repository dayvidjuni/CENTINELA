# CENTINELA — Laboratorio SDN de seguridad defensiva

Proyecto universitario de administración de redes: una red virtual gestionada con **OpenFlow 1.3**
(Open vSwitch + controlador **OS-Ken**), monitorizada por **Suricata**, que aísla de forma temporal y
automática a los equipos que generan alertas, restaura a los autorizados, registra eventos y
métricas, y se administra con una **API REST** y un **panel web** que funcionan sin Internet.

## Topología

```
                 Anfitrión (Linux Mint 22.2, KVM/libvirt)
   ┌───────────────────── centinela-mgmt 192.168.150.0/24 ─────────────────────┐
   │  (NAT solo durante el aprovisionamiento; aislada en la demostración)      │
   │                      .10                 .20 (aislado)      .30 (aislado) │
   │              ┌───────────────┐      ┌─────────────┐     ┌─────────────┐   │
   └──────────────┤ Lab-Centinela ├──────┤ Lab-Victima ├─────┤ Lab-Cliente ├───┘
                  │ OS-Ken · OVS  │      │ App · MySQL │     │ Tráfico de  │
                  │ Suricata · API│      │ Nginx       │     │ prueba      │
                  │ Panel web     │      └──────┬──────┘     └──────┬──────┘
                  │   br-exp      │   exp0 10.10.0.10      exp0 10.10.0.20
                  │ expv0   expc0 │             │                   │
                  └───┬───────┬───┘             │                   │
                      │       └── centinela-exp-c (L2 aislada) ─────┘
                      └────────── centinela-exp-v (L2 aislada) ─┘
```

Todo el tráfico experimental entre Víctima y Cliente atraviesa el `br-exp` de Lab-Centinela, donde
OS-Ken decide los flujos y Suricata lo inspecciona. La red experimental no tiene salida física.

## Uso diario (exposición)

```bash
./centinela.sh iniciar --abrir   # enciende y verifica todo, abre el dashboard
./centinela.sh credenciales      # usuario/contraseña del dashboard
./centinela.sh demo              # demostración en terminal (o «Modo exposición» en el dashboard)
./centinela.sh detener           # apagado ordenado
```

Guía para el día de la exposición: [`docs/GUIA_EXPOSICION.md`](docs/GUIA_EXPOSICION.md).

**Informe académico final (APA 7):** [`ENTREGA_FINAL/Informe_CENTINELA.pdf`](ENTREGA_FINAL/Informe_CENTINELA.pdf) y su versión editable `Informe_CENTINELA.docx`. Se regenera sin Internet con `/usr/bin/python3.12 docs/informe/generar_informe.py` (imágenes: `docs/informe/preparar_imagenes.py`).

## Inicio rápido (construcción desde cero)

```bash
scripts/download_assets.sh          # descargas reanudables y verificadas (solo con Internet)
infrastructure/01_networks.sh       # redes libvirt (añadir --offline para cortar la NAT)
infrastructure/02_storage.sh        # pool + imagen base
infrastructure/03_vms.sh            # VMs con cloud-init
scripts/harvest_vm_debs.sh          # guarda los .deb de las VMs para reinstalar offline
scripts/push_offline_to_vms.sh      # wheels y reglas dentro de las VMs
scripts/check_offline.sh            # verificación real de preparación offline
ssh -F infrastructure/ssh_config lab-centinela
```

## Estado (2026-12-16)

Fases 0–11 completadas y verificadas sin Internet: infraestructura, VMs, Open vSwitch con
OpenFlow 1.3, controlador OS-Ken propio, Portal Académico con MySQL, sensor Suricata, procesador
de alertas, cuarentena temporal automática, **API REST, dashboard y métricas en tiempo real**.

**Abrir CENTINELA**: `scripts/dashboard.sh start` → <http://127.0.0.1:8090/>
(credenciales: `scripts/dashboard.sh credenciales`).

**Demostración de seguridad**: `scripts/demo_seguridad.sh [--paso-a-paso] [--duracion 15|30|60|120]`
(ver `docs/DEMO_SEGURIDAD.md`).

```bash
scripts/deploy_ovs.sh               # fase 3: br-exp en Lab-Centinela
scripts/deploy_controller.sh        # fase 4: controlador OS-Ken (systemd)
scripts/deploy_portal.sh            # fase 5: Portal Académico en Lab-Victima
scripts/init_portal_db.sh --reset   # regenerar datos de demostración
scripts/net_status.sh               # estado de la red: OVS, controlador, MAC, flujos, contadores
scripts/logs.sh events              # registros (controller|events|ovs|portal|nginx|mysql)
scripts/test_fase3.sh; scripts/test_fase4.sh [--reboot]; scripts/test_fase5.sh [--reboot]
scripts/portal_tunnel.sh start      # ver el portal en http://127.0.0.1:8088/ (vía Lab-Cliente)
scripts/deploy_suricata.sh          # fase 6: sensor Suricata sobre mon0
scripts/deploy_alerts.sh            # fase 7: procesador de alertas
scripts/security_status.sh          # servicios, salud del sensor, métricas, cuarentenas, recursos
scripts/alertas.sh 20               # alertas recientes (hora de Perú)
scripts/generar_evento.sh info|advertencia|cuarentena|normal
scripts/cuarentena.sh estado|restaurar|duracion 30
scripts/test_fase6.sh; scripts/test_fase7.sh; scripts/test_fase8.sh [--reboot]
```

Documentación técnica: `docs/ARQUITECTURA_RED.md`, `docs/CONTROLADOR_SDN.md`,
`docs/PORTAL_ACADEMICO.md`, `docs/PRUEBAS_FASES_3_4_5.md`, `docs/SURICATA.md`,
`docs/PROCESAMIENTO_ALERTAS.md`, `docs/MOTOR_POLITICAS.md`, `docs/DEMO_SEGURIDAD.md`,
`docs/PRUEBAS_FASES_6_7_8.md`, `docs/API_REST.md`, `docs/DASHBOARD.md`, `docs/TOPOLOGIA_INTERACTIVA.md`,
`docs/METRICAS.md`, `docs/MODO_DEMOSTRACION.md`, `docs/PRUEBAS_FASES_9_10_11.md`.

Más detalle en `CLAUDE.md`, `ESTADO_ACTUAL.md`, `PROGRESO.md`, `ROADMAP.md` y `DESCARGAS.md`.
