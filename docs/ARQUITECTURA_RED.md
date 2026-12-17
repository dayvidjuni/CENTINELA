# Arquitectura de red de CENTINELA

## 1. Idea general

El laboratorio tiene **dos redes que nunca se mezclan**:

| Red | Para qué sirve | Quién la usa | ¿Pasa por la SDN? |
|---|---|---|---|
| **Administración** `centinela-mgmt` 192.168.150.0/24 | SSH, despliegue de scripts, gestión | anfitrión ↔ cada VM | No |
| **Experimental** 10.10.0.0/24 | Tráfico "de producción": el Portal Académico y las pruebas | Cliente ↔ Víctima (y Centinela) | **Sí**, siempre por `br-exp` |

Separarlas es una buena práctica de redes (equivale a una VLAN de gestión fuera de banda):
si la red experimental se aísla o se ataca, el administrador no pierde el acceso a los equipos.

```
                        ANFITRIÓN (Linux Mint, KVM/libvirt)
  ── centinela-mgmt (virbr-cmgmt 192.168.150.1, sin NAT en modo demostración) ──────────
        │ .10                          │ .20 (puerto aislado)        │ .30 (puerto aislado)
  ┌─────┴─────────────────────┐  ┌─────┴──────────┐            ┌─────┴──────────┐
  │ Lab-Centinela             │  │ Lab-Victima    │            │ Lab-Cliente    │
  │  OS-Ken 127.0.0.1:6653    │  │  Nginx         │            │  curl, ping,   │
  │  API estado 127.0.0.1:8080│  │  10.10.0.10:80 │            │  túnel portal  │
  │  ┌──── br-exp (OVS) ────┐ │  │  FastAPI :8000 │            │                │
  │  │ LOCAL 10.10.0.1      │ │  │  MySQL :3306   │            │                │
  │  │ expv0 (1) expc0 (2)  │ │  │  (solo locales)│            │                │
  │  │ mon0 (10) ← espejo   │ │  └──────┬─────────┘            └──────┬─────────┘
  │  └──┬───────────┬───────┘ │     exp0 10.10.0.10               exp0 10.10.0.20
  └─────┼───────────┼─────────┘         │                              │
        │           └──── centinela-exp-c (L2 aislada, sin IP) ────────┘
        └──────────────── centinela-exp-v (L2 aislada, sin IP) ─┘
```

## 2. Por qué Víctima y Cliente no están en la misma red libvirt

Si ambas VMs estuvieran conectadas al mismo bridge, podrían hablar **directamente**, sin pasar
por OpenFlow, y CENTINELA no podría aislarlas. Por eso cada una tiene un **enlace punto a punto**
con Lab-Centinela (`centinela-exp-v` y `centinela-exp-c`). El único camino entre ellas es el
switch `br-exp`, que obedece al controlador. Es el mismo principio que un switch físico con
cada equipo en su propio puerto.

## 3. Open vSwitch `br-exp` (fase 3)

| Parámetro | Valor | Motivo |
|---|---|---|
| Protocolo | solo `OpenFlow13` | Requisito del proyecto; se rechaza OpenFlow 1.0 |
| `fail-mode` | `secure` | Sin controlador **no** se aprende ni se reenvía nada nuevo (no degrada a switch normal) |
| `datapath-id` | `0000000000000001` | Identificador estable para el controlador y la API |
| `disable-in-band` | `true` | OVS no añade flujos ocultos; todo lo visible en `dump-flows` es todo lo que hay |
| Puertos | `expv0`=1, `expc0`=2, `mon0`=10 | Números fijos (`ofport_request`) para reglas reproducibles |
| `LOCAL` | 10.10.0.1/24 | Presencia de Lab-Centinela en la red experimental |
| Controlador | `tcp:127.0.0.1:6653`, `out-of-band`, reintento 2 s | Solo local; reconexión rápida |
| Espejo `mon-exp` | todo el tráfico → `mon0` | Interfaz de monitorización para Suricata (fase 6) |

**Persistencia.** La base de datos de OVS conserva la configuración entre reinicios, y además el
servicio `centinela-ovs.service` ejecuta `/opt/centinela/bin/ovs-setup.sh` en cada arranque
(idempotente: reaplica IP, espejo y parámetros). Script del anfitrión: `scripts/deploy_ovs.sh`.

**Verificación de "fail secure".** Con el controlador detenido y los flujos borrados, Cliente no
alcanza a Víctima ni a Centinela (100 % de pérdida): `evidence/phase3/02_fail_secure_sin_controlador.txt`.

## 4. El espejo para Suricata

Un *port mirror* copia cada trama que atraviesa `br-exp` hacia `mon0`. Se comprobó que cada
paquete aparece **una sola vez** (4 pings → 8 paquetes: 4 peticiones y 4 respuestas) y que el
tráfico HTTP del portal también se copia (`evidence/phase3/03_espejo_mon0.txt`,
`evidence/phase5/09_trafico_sdn.txt`). El controlador descarta todo lo que *entra* por `mon0`
(regla de prioridad 100), así el puerto de monitorización no puede inyectar tráfico.

## 5. Aislamiento de la administración

- Las NIC de administración de Víctima y Cliente usan `<port isolated='yes'/>` de libvirt:
  pueden hablar con el anfitrión y con Centinela, **pero no entre ellas**. Así no existe un
  "atajo" por la red de gestión que invalide las pruebas de aislamiento.
- Nginx del portal escucha **solo** en 10.10.0.10; MySQL y la API interna, solo en 127.0.0.1.
- El controlador escucha solo en 127.0.0.1 (6653 y 8080) y, como defensa en profundidad, la
  tabla nftables `inet centinela_ctl` descarta esos puertos en cualquier interfaz que no sea `lo`.
- Sin Internet: la red de administración está en modo aislado (`scripts/lab_network_mode.sh status`).

## 6. Hallazgo: tramas de las interfaces tap del anfitrión

Al levantarse, las interfaces tap del anfitrión (`vnetX`, MAC `fe:54:00:…`) emiten tramas IPv6
(descubrimiento de vecinos/MLD) hacia los bridges experimentales. No hay ruta IP del anfitrión
(los bridges no tienen dirección y su IPv6 está desactivado), pero el controlador llegaba a
*aprender* esas MAC. Solución sin tocar el anfitrión: regla OpenFlow configurable
(`drop_src_macs`) que descarta `fe:54:00:00:00:00/ff:ff:ff:00:00:00` con prioridad 90.
Evidencia: `evidence/phase4/12_hallazgo_tap_ipv6.txt`.

## 7. Ver el portal desde el anfitrión sin crear rutas alternativas

`scripts/portal_tunnel.sh start` abre un túnel SSH **hacia Lab-Cliente**; Lab-Cliente es quien
abre la conexión a 10.10.0.10:80 por su `exp0`. Recorrido:

```
navegador → 127.0.0.1:8088 → SSH (mgmt) → Lab-Cliente → exp0 → br-exp (OpenFlow + espejo) → Víctima
```

Si CENTINELA aísla a Lab-Cliente, el portal deja de verse en el navegador: el túnel **demuestra**
el aislamiento en lugar de saltárselo. El túnel solo escucha en 127.0.0.1 del anfitrión.
