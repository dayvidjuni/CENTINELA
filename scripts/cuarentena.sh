#!/usr/bin/env bash
# Gestión de cuarentenas de CENTINELA.
#   scripts/cuarentena.sh estado [--json]     cuarentenas activas, historial y contadores
#   scripts/cuarentena.sh restaurar           restauración MANUAL autorizada de Lab-Cliente
#   scripts/cuarentena.sh duracion [15|30|60|120]   consulta o cambia la duración automática
# La restauración exige acceso administrativo (SSH por la red de gestión + sudo en la VM, que
# lee el token de la API local). Queda registrada en el registro de eventos del controlador.
set -uo pipefail
source "$(dirname "$0")/lib.sh"
C=lab-centinela
PYCLI="cd /opt/centinela/alerts && sudo CENTINELA_ALERTS_CONFIG=/etc/centinela/alerts.yaml /opt/centinela/venv-alerts/bin/python -m centinela_alerts.cli"
case "${1:-estado}" in
  estado) vm $C "$PYCLI cuarentenas ${2:-}" ;;
  restaurar)
    vm $C "T=\$(sudo cat /etc/centinela/controller-api.token); curl -s -X POST -H \"X-Centinela-Token: \$T\" \
      -H 'Content-Type: application/json' -d '{\"target\":\"lab-cliente\",\"requested_by\":\"admin:$USER\"}' \
      http://127.0.0.1:8080/v1/quarantines/release" | jq -r 'if .released then "Restaurado manualmente: \(.released.target) (cuarentena \(.released.id))" else "Sin cambios: \(.error)" end' ;;
  duracion)
    if [[ -z "${2:-}" ]]; then vm $C "grep '^quarantine_duration_s' /etc/centinela/alerts.yaml"; exit 0; fi
    [[ "$2" =~ ^(15|30|60|120)$ ]] || { echo "Duración permitida: 15, 30, 60 o 120 s"; exit 2; }
    vm $C "sudo sed -i 's/^quarantine_duration_s: [0-9]*/quarantine_duration_s: $2/' /etc/centinela/alerts.yaml && \
      sudo systemctl restart centinela-alerts && grep '^quarantine_duration_s' /etc/centinela/alerts.yaml" ;;
  *) echo "uso: $0 estado|restaurar|duracion [N]"; exit 2 ;;
esac
