#!/usr/bin/env bash
# Estado de la red SDN: VMs, OVS, controlador, tabla MAC, flujos y contadores.
#   scripts/net_status.sh [--json]
set -uo pipefail
source "$(dirname "$0")/lib.sh"
C=lab-centinela
if [[ "${1:-}" == "--json" ]]; then vm $C 'curl -s http://127.0.0.1:8080/v1/status'; exit; fi

echo "== Máquinas virtuales"; virsh -c qemu:///system list --all | grep Lab
echo "== Red de administración: $("$ROOT/scripts/lab_network_mode.sh" status)"
echo "== Servicios en Lab-Centinela"
vm $C 'for s in openvswitch-switch centinela-ovs centinela-controller; do printf "  %-22s %s\n" $s "$(systemctl is-active $s)"; done'
echo "== Open vSwitch"
vm $C 'sudo ovs-vsctl show | sed "s/^/  /"; echo "  fail_mode=$(sudo ovs-vsctl get-fail-mode br-exp)  protocols=$(sudo ovs-vsctl get Bridge br-exp protocols)"'
echo "== Controlador (API local 127.0.0.1:8080)"
vm $C 'curl -s http://127.0.0.1:8080/v1/status | jq "{version: .controller.version, uptime_s: .controller.uptime_s, policy: .controller.policy.name, counters: .controller.counters, switches: [.switches[] | {dpid, connected, ofp_version}], mac_count, flow_count}"'
echo "== Tabla MAC"
vm $C 'curl -s http://127.0.0.1:8080/v1/macs | jq -r ".mac_table | to_entries[] | .key as \$d | .value | to_entries[] | \"  dpid \(\$d)  \(.key)  puerto \(.value.port)\""'
echo "== Flujos OpenFlow 1.3"
vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp | sed "s/^ */  /"'
echo "== Contadores por puerto"
vm $C 'curl -s http://127.0.0.1:8080/v1/ports | jq -r ".ports[][] | \"  \(.name|tostring|.[0:18])\tRX \(.rx_packets) pkts/\(.rx_bytes) B\tTX \(.tx_packets) pkts/\(.tx_bytes) B\""'
