#!/usr/bin/env bash
# Estado del sistema defensivo: servicios, salud de Suricata, procesador, cuarentenas y recursos.
#   scripts/security_status.sh [--json]
set -uo pipefail
source "$(dirname "$0")/lib.sh"
C=lab-centinela
if [[ "${1:-}" == "--json" ]]; then vm $C 'sudo cat /var/lib/centinela/alerts/estado.json'; exit; fi
echo "== Servicios (Lab-Centinela)"
vm $C 'for s in openvswitch-switch centinela-ovs centinela-controller centinela-suricata centinela-alerts; do
  printf "  %-22s %-8s %s\n" $s "$(systemctl is-active $s)" "$(systemctl is-enabled $s)"; done'
echo "== Salud del sensor Suricata"
vm $C 'S=/run/suricata-centinela/command.socket
  printf "  uptime: %ss   " "$(sudo suricatasc -c uptime $S | jq -r .message)"
  sudo suricatasc -c "iface-stat mon0" $S | jq -r "\"  mon0: \(.message.pkts) paquetes, \(.message.drop) descartados, \(.message[\"invalid-checksums\"]) checksums inválidos\""
  f=/var/log/suricata/centinela/eve.json; echo "  eve.json: $(sudo stat -c %s $f) bytes, última escritura hace $(( $(date +%s) - $(sudo stat -c %Y $f) ))s"
  echo "  memoria del servicio: $(( $(systemctl show centinela-suricata -p MemoryCurrent --value) / 1048576 )) MB (máx. 1200 MB)"'
echo "== Procesador de alertas y métricas"
vm $C 'sudo cat /var/lib/centinela/alerts/estado.json' | jq -r '
  "  generado: \(.generado_utc) UTC · uptime \(.procesador.uptime_s)s · líneas \(.procesador.lineas) · alertas nuevas \(.procesador.alertas_nuevas) · duplicadas \(.procesador.duplicadas) · JSON inválido \(.procesador.json_invalido)",
  "  eventos totales: \(.eventos.total) · por severidad: \(.eventos.por_severidad|tostring) · en revisión: \(.eventos.marcados_revision)",
  "  por política: \(.eventos.por_politica|tostring)",
  "  cuarentenas: \(if (.cuarentenas|type)=="object" then "activas \(.cuarentenas.activas), contadores \(.cuarentenas.contadores|tostring)" else .cuarentenas end)",
  "  tiempo evento→política aplicada (ms): \(.tiempos_ms.evento_a_politica_aplicada|tostring)",
  "  sensor: \(.sensor_suricata|tostring)",
  "  recursos: suricata \(.recursos.suricata.rss_mb // "?") MB · controlador \(.recursos.controlador.rss_mb // "?") MB · procesador \(.recursos.procesador_alertas.rss_mb // "?") MB · RAM VM \(.recursos.sistema.ram_usada_mb)/\(.recursos.sistema.ram_total_mb) MB · carga \(.recursos.sistema.carga_1m)"'
