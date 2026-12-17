# Fase 6 — Sensor Suricata de CENTINELA

## 1. Qué hace y dónde

Suricata 7.0.3 (el paquete de Ubuntu ya instalado) corre **dentro de Lab-Centinela** y escucha
**solo** la interfaz `mon0`, que recibe una copia de todo el tráfico del switch `br-exp` gracias
al espejo OVS `mon-exp`. Es un **IDS pasivo**: observa copias, no está en el camino de los
paquetes, así que aunque fallara nunca cortaría el tráfico.

```
Lab-Cliente ─expc0─┐                     ┌─ espejo mon-exp ─► mon0 ─► Suricata ─► eve.json
                   ├── br-exp (OpenFlow) ┤
Lab-Victima ─expv0─┘                     └─ reenvío normal según los flujos del controlador
```

No se monitorizan ni la red de administración (`mgmt0`) ni las interfaces del anfitrión:
`suricatasc -c iface-list` devuelve únicamente `["mon0"]`.

Antes de configurar Suricata se verificó el espejo: 3 peticiones HTTP de Cliente produjeron
35 paquetes en `mon0` en **ambos sentidos** (`evidence/phase6/00_verificacion_espejo.txt`).

## 2. Configuración reproducible

`suricata/config/build_config.py` parte del `suricata.yaml` **original de la distribución** y
cambia solo lo necesario; el resultado es `/etc/suricata/centinela.yaml`:

| Parámetro | Valor | Motivo |
|---|---|---|
| `HOME_NET` | `[10.10.0.0/24]` | Solo la red experimental |
| `af-packet` | `mon0`, 1 hilo, `cluster_flow` | Captura pasiva del espejo |
| `checksum-checks` / `checksum-validation` | `no` | virtio/OVS delegan los checksums: sin esto Suricata descartaría flujos válidos |
| `outputs` | solo `eve.json` (alert, http, stats) | Registro estructurado; sin `fast.log` ni pcap |
| `payload`, `packet`, `http-body` | desactivados | **Privacidad**: no se guardan contenidos |
| `request/response-body-limit` | `0` | No se inspeccionan cuerpos (p. ej. el login) |
| `ethernet: yes` | MAC de origen/destino en EVE | Permite verificar la identidad del equipo (fase 8) |
| `detect.profile` | `low`; memcaps reducidos | Laboratorio pequeño |
| `unix-command` | `/run/suricata-centinela/command.socket` | Comprobaciones de salud con `suricatasc` |
| `stats` | cada 30 s en EVE | Paquetes capturados, descartados, alertas |

Validación: `suricata -T -c /etc/suricata/centinela.yaml` (también como `ExecStartPre` del servicio).

## 3. Reglas

### Reglas locales de demostración (`suricata/rules/local.rules`)

| SID | Categoría | Cómo se activa | Efecto (fases 7-8) |
|---|---|---|---|
| 9100001 | Evento informativo de laboratorio | `GET /centinela-demo/info` **y** cabecera `X-Centinela-Demo: info` | Registrar; mantener conectividad |
| 9100002 | Evento de advertencia de laboratorio | ruta `/centinela-demo/advertencia` + cabecera | Registrar; marcar para revisión |
| 9100003 | Demostración de cuarentena | ruta `/centinela-demo/cuarentena` + cabecera | **Única** regla que puede aislar (solo Lab-Cliente) |

Los marcadores son **inocuos**: una ruta dedicada que Nginx responde con un texto fijo, más una
cabecera explícita. Ningún enlace del portal usa esas rutas ni esa cabecera, así que la
navegación ordinaria **nunca** las activa (verificado: 12 peticiones normales, incluido un login
real → 0 alertas locales, 0 cuarentenas). No contienen datos personales ni credenciales.

### Reglas ET Open (observación)

Subconjunto de ET Open 7.0.3 tomado de la copia local verificada (`offline/rules/`):
scan, web_server, attack_response, dos, exploit, sql y user_agents → **3 957 reglas**. Se usan
solo para **observar y registrar**: el procesador las clasifica con la política `observacion` y
nunca pueden provocar una cuarentena. Los avisos `flowbit … checked but not set` del registro son
esperables al cargar un subconjunto y no afectan al funcionamiento.

## 4. Servicio, rotación y recursos

- `centinela-suricata.service`: valida antes de arrancar, `Restart=on-failure`, arranca después
  de `centinela-ovs` (necesita `mon0`). La instancia por defecto de Ubuntu queda **enmascarada**.
- Límites: `MemoryMax=1200M`, `CPUQuota=150%`, `Nice=5`. Consumo medido: **≈110 MB** de RAM,
  0 paquetes descartados.
- Rotación: `/etc/logrotate.d/centinela-suricata` (diaria o >50 MB, 7 copias, `delaycompress`
  para que el procesador termine el fichero rotado; `SIGHUP` para que Suricata reabra `eve.json`).

## 5. Operación

| Tarea | Comando |
|---|---|
| Desplegar / actualizar | `scripts/deploy_suricata.sh` |
| Estado y salud | `scripts/security_status.sh` |
| Generar un evento benigno | `scripts/generar_evento.sh info\|advertencia\|cuarentena\|normal` |
| Pruebas | `scripts/test_fase6.sh [--reboot]` |
