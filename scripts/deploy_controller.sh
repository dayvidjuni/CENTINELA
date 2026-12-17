#!/usr/bin/env bash
# Despliega (idempotente) el controlador SDN en Lab-Centinela como servicio systemd.
# Sin Internet: las dependencias se instalan desde /opt/centinela/offline/wheels/controller.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-centinela

log "Copiando controlador a $H"
vm_push "$H" /tmp/centinela-deploy controller/centinela_controller controller/config \
  controller/systemd controller/requirements.lock
vm "$H" 'set -e
  D=/tmp/centinela-deploy/controller
  # Usuario de servicio sin shell ni privilegios
  id centinela-ctl >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin centinela-ctl
  sudo install -d -m 755 /opt/centinela/controller /etc/centinela
  sudo install -d -m 750 -o centinela-ctl -g centinela-ctl /var/lib/centinela/controller /var/log/centinela
  # venv del controlador (offline, --no-index)
  [ -x /opt/centinela/venv-controller/bin/osken-manager ] || python3 -m venv /opt/centinela/venv-controller
  /opt/centinela/venv-controller/bin/pip install -q --no-index \
      --find-links /opt/centinela/offline/wheels/controller -r $D/requirements.lock
  # Código y configuración
  sudo rm -rf /opt/centinela/controller/centinela_controller
  sudo cp -r $D/centinela_controller /opt/centinela/controller/
  sudo find /opt/centinela/controller -name __pycache__ -prune -exec rm -rf {} +
  sudo chmod -R a+rX /opt/centinela/controller
  sudo install -m 644 $D/config/controller.yaml $D/config/osken.env /etc/centinela/
  # Token de la API local (operaciones de cuarentena). Se genera una vez DENTRO de la VM.
  if ! sudo test -s /etc/centinela/controller-api.token; then
    python3 -c "import secrets; print(secrets.token_urlsafe(32))" | sudo tee /etc/centinela/controller-api.token >/dev/null
  fi
  sudo chown root:centinela-ctl /etc/centinela/controller-api.token
  sudo chmod 640 /etc/centinela/controller-api.token
  sudo install -m 644 $D/config/controller-guard.nft /etc/centinela/
  sudo install -m 644 $D/systemd/centinela-controller.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable centinela-controller.service >/dev/null 2>&1
  sudo systemctl restart centinela-controller.service
  rm -rf /tmp/centinela-deploy'
log "Esperando conexión del switch"
for _ in $(seq 20); do
  vm "$H" 'sudo ovs-vsctl --bare --columns=is_connected list Controller' | grep -q true && break; sleep 1
done
vm "$H" 'systemctl is-active centinela-controller; sudo ovs-vsctl --columns=target,is_connected list Controller; ss -ltnp 2>/dev/null | grep -E ":6653|:8080" || sudo ss -ltn | grep -E ":6653|:8080"'
