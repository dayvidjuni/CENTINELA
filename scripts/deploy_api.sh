#!/usr/bin/env bash
# Despliega (idempotente) la API REST de CENTINELA y el dashboard en Lab-Centinela. Sin Internet.
#   scripts/deploy_api.sh            → API + dashboard (si frontend/dist existe)
# Credenciales: se generan UNA vez en infrastructure/secrets/ (excluido de Git); a la VM solo
# viaja el hash scrypt. Consultarlas con: scripts/dashboard.sh credenciales
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-centinela
SEC="$ROOT/infrastructure/secrets"
umask 077
for u in admin observador; do
  [[ -s "$SEC/dashboard_$u.password" ]] || python3 -c 'import secrets; print(secrets.token_urlsafe(12))' > "$SEC/dashboard_$u.password"
done
[[ -s "$SEC/agent.token" ]] || { echo "Falta el token del agente: ejecuta scripts/deploy_agents.sh"; exit 1; }
TMPU=$(mktemp)
PYTHONPATH="$ROOT/backend" "$ROOT/.venv-api/bin/python" - "$SEC" > "$TMPU" <<'PY'
import json, sys
from centinela_api.auth import hash_password
sec = sys.argv[1]
users = [{"usuario": u, "rol": rol, "hash": hash_password(open(f"{sec}/dashboard_{u}.password").read().strip())}
         for u, rol in (("admin", "admin"), ("observador", "observador"))]
print(json.dumps({"usuarios": users}, indent=1))
PY
umask 022
log "Copiando API a $H"
vm "$H" 'rm -rf /tmp/api-deploy && mkdir -p /tmp/api-deploy'
vm_push "$H" /tmp/api-deploy backend/centinela_api backend/config backend/systemd backend/requirements-api.txt \
  alerts/systemd/centinela-alerts.service
[[ -f "$ROOT/frontend/dist/index.html" ]] && vm_push "$H" /tmp/api-deploy frontend/dist
scp -q -F "$SSH_CFG" "$TMPU" "$H:/tmp/api-deploy/users.json"; rm -f "$TMPU"
scp -q -F "$SSH_CFG" "$SEC/agent.token" "$H:/tmp/api-deploy/agent.token"
vm "$H" 'set -e; D=/tmp/api-deploy
  id centinela-api >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin centinela-api
  sudo usermod -aG centinela-ctl centinela-api          # leer el token de la API del controlador
  # Base de alertas: lectura (solo lectura) para el grupo centinela-api
  sudo install -m 644 $D/alerts/systemd/centinela-alerts.service /etc/systemd/system/centinela-alerts.service
  sudo chgrp -R centinela-api /var/lib/centinela/alerts
  sudo chmod 2750 /var/lib/centinela/alerts; sudo find /var/lib/centinela/alerts -type f -exec chmod 0640 {} +
  sudo chmod 755 /var/lib/centinela
  # Entorno Python (offline)
  [ -x /opt/centinela/venv-api/bin/uvicorn ] || python3 -m venv /opt/centinela/venv-api
  /opt/centinela/venv-api/bin/pip install -q --no-index --find-links /opt/centinela/offline/wheels/api -r $D/backend/requirements-api.txt
  sudo install -d -m 755 /opt/centinela/api
  sudo rm -rf /opt/centinela/api/centinela_api; sudo cp -r $D/backend/centinela_api /opt/centinela/api/
  sudo find /opt/centinela/api -name __pycache__ -prune -exec rm -rf {} +
  sudo chmod -R a+rX /opt/centinela/api
  if [ -d $D/frontend/dist ]; then sudo rm -rf /opt/centinela/dashboard; sudo cp -r $D/frontend/dist /opt/centinela/dashboard; sudo chmod -R a+rX /opt/centinela/dashboard; fi
  sudo install -m 644 $D/backend/config/api.yaml /etc/centinela/api.yaml
  sudo install -m 640 -o root -g centinela-api $D/users.json /etc/centinela/dashboard-users.json
  sudo install -m 640 -o root -g centinela-api $D/agent.token /etc/centinela/agent.token
  sudo install -d -m 750 -o centinela-api -g centinela-api /var/lib/centinela/api
  sudo install -m 644 $D/backend/systemd/centinela-api.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl restart centinela-alerts
  sudo systemctl enable centinela-api >/dev/null 2>&1; sudo systemctl restart centinela-api
  rm -rf $D
  for i in $(seq 20); do curl -sf http://127.0.0.1:8090/api/salud >/dev/null && break; sleep 0.5; done
  echo "centinela-api: $(systemctl is-active centinela-api) · $(curl -s http://127.0.0.1:8090/api/salud)"'
