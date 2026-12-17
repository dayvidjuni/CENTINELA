#!/usr/bin/env bash
# Alertas recientes procesadas por CENTINELA (hora de Perú).
#   scripts/alertas.sh [N] [--json]
set -uo pipefail
source "$(dirname "$0")/lib.sh"
vm lab-centinela "cd /opt/centinela/alerts && sudo CENTINELA_ALERTS_CONFIG=/etc/centinela/alerts.yaml \
  /opt/centinela/venv-alerts/bin/python -m centinela_alerts.cli recientes ${1:-15} ${2:-}"
