#!/usr/bin/env bash
# (Re)inicializa la base de datos de demostración del Portal Académico en Lab-Victima.
#   scripts/init_portal_db.sh          → crea lo que falte, no borra datos existentes
#   scripts/init_portal_db.sh --reset  → borra y regenera las tablas con los datos de demostración
set -euo pipefail
source "$(dirname "$0")/lib.sh"
ARG=""; [[ "${1:-}" == "--reset" ]] && ARG="--reset"
vm lab-victima "sudo bash -c 'set -a; source /etc/portal-academico/admin.env; set +a;
  cd /opt/portal/app && /opt/portal/venv/bin/python -m portal.manage init $ARG'"
# Las sesiones activas quedan invalidadas si se regeneró la BD
[[ -n $ARG ]] && vm lab-victima 'sudo systemctl restart portal-academico' || true
