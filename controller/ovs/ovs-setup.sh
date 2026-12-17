#!/usr/bin/env bash
# Configuración idempotente de Open vSwitch en Lab-Centinela (se ejecuta DENTRO de la VM, como root).
# La invoca centinela-ovs.service en cada arranque y scripts/deploy_ovs.sh desde el anfitrión.
#
#   br-exp  (OpenFlow13, fail-mode=secure, dpid fijo, sin flujos in-band ocultos)
#    ├─ expv0  ofport 1  → enlace L2 hacia Lab-Victima  (red libvirt centinela-exp-v)
#    ├─ expc0  ofport 2  → enlace L2 hacia Lab-Cliente  (red libvirt centinela-exp-c)
#    ├─ mon0   ofport 10 → puerto interno de monitorización (destino del espejo para Suricata)
#    └─ LOCAL            → 10.10.0.1/24 (presencia de Lab-Centinela en la red experimental)
set -euo pipefail
CONF=/etc/centinela/ovs.env
[[ -f $CONF ]] && source "$CONF"
BR=${BR:-br-exp}
DPID=${DPID:-0000000000000001}
BR_MAC=${BR_MAC:-52:54:00:ce:0a:01}
BR_IP=${BR_IP:-10.10.0.1/24}
CONTROLLER=${CONTROLLER:-tcp:127.0.0.1:6653}
MON=${MON:-mon0}
MIRROR=${MIRROR:-mon-exp}

V() { ovs-vsctl --timeout=10 "$@"; }

# Esperar a ovsdb-server/ovs-vswitchd (tras el arranque pueden tardar unos segundos)
for _ in $(seq 30); do V show >/dev/null 2>&1 && break; sleep 1; done

for ifc in expv0 expc0; do
  ip link show "$ifc" >/dev/null 2>&1 || { echo "ERROR: falta la interfaz $ifc"; exit 1; }
  ip -4 addr show dev "$ifc" | grep -q inet && { echo "ERROR: $ifc tiene IP; debe ser un puerto L2"; exit 1; }
done

V --may-exist add-br "$BR" -- set Bridge "$BR" \
    protocols=OpenFlow13 fail_mode=secure \
    other-config:datapath-id="$DPID" other-config:hwaddr="$BR_MAC" \
    other-config:disable-in-band=true

V --may-exist add-port "$BR" expv0 -- set Interface expv0 ofport_request=1
V --may-exist add-port "$BR" expc0 -- set Interface expc0 ofport_request=2
V --may-exist add-port "$BR" "$MON" -- set Interface "$MON" type=internal ofport_request=10

# Controlador local; solo conexión saliente a 127.0.0.1 (no se expone en ninguna red)
if [[ "$(V get-controller "$BR")" != "$CONTROLLER" ]]; then V set-controller "$BR" "$CONTROLLER"; fi
V set Controller "$BR" connection_mode=out-of-band max_backoff=2000 inactivity_probe=5000

# Espejo: todo el tráfico del bridge se copia a mon0 (Suricata lo leerá en la fase 6)
if [[ -z "$(V --bare --columns=_uuid find Mirror name="$MIRROR")" ]]; then
  V -- --id=@p get Port "$MON" \
    -- --id=@m create Mirror name="$MIRROR" select_all=true output_port=@p \
    -- add Bridge "$BR" mirrors @m >/dev/null
fi

# Direccionamiento de Lab-Centinela en la red experimental; mon0 sin IP ni IPv6
sysctl -qw "net.ipv6.conf.$MON.disable_ipv6=1" "net.ipv6.conf.$BR.disable_ipv6=1"
ip link set "$MON" up
ip link set "$BR" up
ip addr replace "$BR_IP" dev "$BR"
# Sin offloads en el puerto de monitorización: Suricata debe ver los paquetes reales
ethtool -K "$MON" gro off lro off tso off gso off >/dev/null 2>&1 || true

echo "OVS $BR configurado: $(V get-fail-mode "$BR"), $(V get Bridge "$BR" protocols), controlador $(V get-controller "$BR")"
