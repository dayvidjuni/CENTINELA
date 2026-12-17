#!/usr/bin/env bash
# Despliega (idempotente) el Portal Académico en Lab-Victima.
#   scripts/deploy_portal.sh              → actualiza código/config, conserva los datos
#   scripts/deploy_portal.sh --reset-db   → además regenera la BD de demostración
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-victima; RESET=""
[[ "${1:-}" == "--reset-db" ]] && RESET="--reset"

log "Copiando Portal Académico a $H"
vm "$H" 'rm -rf /tmp/portal-deploy'
vm_push "$H" /tmp/portal-deploy academic-app/portal academic-app/static academic-app/deploy academic-app/requirements.txt
log "Instalando (offline) y configurando servicios"
vm "$H" "sudo bash /tmp/portal-deploy/academic-app/deploy/vm-install.sh /tmp/portal-deploy/academic-app $RESET && rm -rf /tmp/portal-deploy"
