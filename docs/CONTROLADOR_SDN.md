# Controlador SDN de CENTINELA (OS-Ken 3.1.1, OpenFlow 1.3)

## 1. Qué hace

En una red SDN el **switch** (Open vSwitch) solo ejecuta reglas; las **decisiones** las toma el
**controlador**. Nuestro controlador es un conmutador L2 con aprendizaje MAC, preparado para
añadir políticas defensivas (aislamiento) en fases posteriores sin reescribir la parte de red.

## 2. Ciclo de vida de un paquete

1. El switch se conecta → `SwitchFeatures`: el controlador borra los flujos antiguos de CENTINELA,
   instala la **regla table-miss** (prioridad 0: "lo desconocido, al controlador"), la regla que
   descarta lo que entra por `mon0` (prioridad 100) y la que descarta orígenes ajenos (prioridad 90).
2. Llega una trama sin regla → `Packet-In` al controlador.
3. El controlador **aprende** `MAC origen → puerto de entrada`.
4. Pregunta a la **política** (`policy.py`) si el par origen→destino está permitido.
5. Si conoce el puerto del destino, **instala un flujo** (prioridad 10) con
   `in_port + eth_src + eth_dst → output:puerto`, `idle_timeout` 120 s y aviso al expirar;
   si no lo conoce, **inunda** (FLOOD) esa trama concreta.
6. Los siguientes paquetes de ese par ya no suben al controlador: los reenvía el switch.
7. Cada 5 s pide **estadísticas** de flujos y puertos (paquetes y bytes) y guarda una instantánea.

Se usan flujos por **par de MAC** (no solo por destino) para tener contadores por conversación
y para que en la fase 8 se pueda aislar a un equipo concreto borrando o sustituyendo sus flujos.

## 3. Estructura del código (`controller/centinela_controller/`)

| Módulo | Responsabilidad | Tipo de lógica |
|---|---|---|
| `app.py` | Eventos OpenFlow, aprendizaje, flujos, estadísticas | **Red** |
| `policy.py` | Decide FORWARD/DROP (`allow_all`, `static_deny`; base para la cuarentena) | Aplicación |
| `state.py` | Estado observable (switches, MAC, flujos, puertos), eventos JSONL, instantánea JSON | Aplicación |
| `rest.py` | API de estado de solo lectura (WSGI mínimo, sin dependencias nuevas) | Aplicación |
| `config.py` | Lee `/etc/centinela/controller.yaml`; rechaza claves desconocidas | Configuración |

Pruebas unitarias sin switch: `controller/tests/test_unit.py` (5 pruebas).

## 4. Hallazgos de OS-Ken 3.1.1 (PyPI)

- `osken-manager` funciona con Python 3.12, pero **no carga `ofp_handler` solo**: hay que
  pasarlo explícitamente o el puerto OpenFlow no se abre:
  `osken-manager … os_ken.controller.ofp_handler centinela_controller.app`.
- El paquete no incluye las aplicaciones de ejemplo (`simple_switch_13`) **ni** `os_ken.app.wsgi`;
  por eso la API usa `os_ken.lib.hub.WSGIServer` (eventlet) directamente.

## 5. Servicio systemd

`centinela-controller.service` (Lab-Centinela):

- Usuario sin privilegios `centinela-ctl`, `NoNewPrivileges`, `ProtectSystem=strict`, sin capacidades.
- `Restart=on-failure` (3 s), arranque automático, después de `centinela-ovs.service`.
- Configuración fuera del código: `/etc/centinela/controller.yaml` y `/etc/centinela/osken.env`.
- Antes de arrancar carga la tabla nftables `centinela_ctl` (6653/8080 solo desde `lo`).
- Registros: `journalctl -u centinela-controller` y `/var/log/centinela/controller-events.jsonl`.

Despliegue: `scripts/deploy_controller.sh` (instala dependencias con `pip --no-index` desde el
wheelhouse local). Estado: `scripts/net_status.sh`. Registros: `scripts/logs.sh controller|events`.

## 6. API de estado (solo 127.0.0.1:8080)

`/health`, `/v1/status`, `/v1/switches`, `/v1/macs`, `/v1/flows`, `/v1/ports`, `/v1/events?limit=N`.
La API REST de la fase 9 la consultará localmente. Ejemplo:
`ssh -F infrastructure/ssh_config lab-centinela 'curl -s 127.0.0.1:8080/v1/status | jq'`.

## 7. ¿Qué pasa si el controlador se cae? (comportamiento medido)

Con `fail-mode=secure` (prueba 8, `evidence/phase4/08_recuperacion_controlador.txt`):

| Situación | Resultado observado |
|---|---|
| Flujos ya instalados | **Se conservan** en el switch y siguen reenviando (ping Cliente→Víctima OK) |
| Tráfico nuevo (sin flujo, p. ej. un ARP) | **Se descarta**: la table-miss envía al controlador, que no está |
| Flujos con `idle_timeout` | Expiran tras 120 s sin tráfico; después ese par también queda cortado |
| Reconexión | OVS reintenta cada ≤ 2 s; al reconectar el controlador limpia sus flujos, reinstala la table-miss y vuelve a aprender; la conectividad se recupera en segundos |

Conclusión defendible: la red **falla de forma segura** (no se abre a tráfico no autorizado) y
las conversaciones ya autorizadas no se interrumpen bruscamente.

## 8. Acceso restringido

El puerto OpenFlow y la API escuchan solo en loopback; desde Lab-Cliente, desde la red de
administración y desde el anfitrión las conexiones a 6653/8080 fallan (prueba 7).
