#!/usr/bin/env bash
# Despliega (idempotente) el procesador de alertas en Lab-Centinela. Sin Internet.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-centinela
log "Copiando procesador de alertas a $H"
vm "$H" 'rm -rf /tmp/alerts-deploy'
vm_push "$H" /tmp/alerts-deploy alerts/centinela_alerts alerts/config alerts/systemd alerts/requirements.txt
vm "$H" 'set -e
  D=/tmp/alerts-deploy/alerts
  [ -x /opt/centinela/venv-alerts/bin/python ] || python3 -m venv /opt/centinela/venv-alerts
  /opt/centinela/venv-alerts/bin/pip install -q --no-index --find-links /opt/centinela/offline/wheels/controller -r $D/requirements.txt
  sudo install -d -m 755 /opt/centinela/alerts
  sudo rm -rf /opt/centinela/alerts/centinela_alerts
  sudo cp -r $D/centinela_alerts /opt/centinela/alerts/
  sudo find /opt/centinela/alerts -name __pycache__ -prune -exec rm -rf {} +
  sudo chmod -R a+rX /opt/centinela/alerts
  sudo install -d -m 750 /var/lib/centinela/alerts
  # La duración elegida con scripts/cuarentena.sh se conserva entre despliegues
  DUR=$(sudo grep -oP "^quarantine_duration_s: \K[0-9]+" /etc/centinela/alerts.yaml 2>/dev/null || echo 30)
  sudo install -m 644 $D/config/alerts.yaml /etc/centinela/alerts.yaml
  sudo sed -i "s/^quarantine_duration_s: [0-9]*/quarantine_duration_s: $DUR/" /etc/centinela/alerts.yaml
  sudo install -m 644 $D/systemd/centinela-alerts.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable centinela-alerts.service >/dev/null 2>&1
  sudo systemctl restart centinela-alerts.service
  rm -rf /tmp/alerts-deploy
  sleep 3
  echo "centinela-alerts: $(systemctl is-active centinela-alerts)"
  sudo journalctl -u centinela-alerts -n 5 --no-pager -o cat'
