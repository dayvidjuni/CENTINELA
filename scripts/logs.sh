#!/usr/bin/env bash
# Consulta de registros del laboratorio.
#   scripts/logs.sh controller [N]   → journal del controlador
#   scripts/logs.sh events [N]       → eventos JSONL del controlador
#   scripts/logs.sh ovs [N]          → ovs-vswitchd
#   scripts/logs.sh portal [N]       → servicio del Portal Académico (Lab-Victima)
#   scripts/logs.sh nginx [N]        → accesos Nginx del portal
#   scripts/logs.sh mysql [N]        → error log de MySQL
set -uo pipefail
source "$(dirname "$0")/lib.sh"
what=${1:-events}; n=${2:-30}
case "$what" in
  controller) vm lab-centinela "sudo journalctl -u centinela-controller -n $n --no-pager -o short-iso" ;;
  events)     vm lab-centinela "sudo tail -n $n /var/log/centinela/controller-events.jsonl" | jq -r '"\(.ts) [\(.level)] \(.type): \(.message)"' ;;
  ovs)        vm lab-centinela "sudo tail -n $n /var/log/openvswitch/ovs-vswitchd.log" ;;
  portal)     vm lab-victima "sudo journalctl -u portal-academico -n $n --no-pager -o short-iso" ;;
  nginx)      vm lab-victima "sudo tail -n $n /var/log/nginx/portal_access.log" ;;
  mysql)      vm lab-victima "sudo tail -n $n /var/log/mysql/error.log" ;;
  *) echo "uso: $0 controller|events|ovs|portal|nginx|mysql [N]"; exit 2 ;;
esac
