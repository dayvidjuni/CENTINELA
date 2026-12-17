#!/usr/bin/env bash
# Despliega (idempotente) la configuración de Open vSwitch en Lab-Centinela.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-centinela

log "Copiando configuración OVS a $H"
vm_push "$H" /tmp/centinela-deploy controller/ovs controller/systemd/centinela-ovs.service
vm "$H" 'set -e
  sudo install -d -m 755 /opt/centinela/bin /etc/centinela
  sudo install -m 755 /tmp/centinela-deploy/controller/ovs/ovs-setup.sh /opt/centinela/bin/ovs-setup.sh
  sudo install -m 644 /tmp/centinela-deploy/controller/ovs/ovs.env /etc/centinela/ovs.env
  sudo install -m 644 /tmp/centinela-deploy/controller/systemd/centinela-ovs.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable centinela-ovs.service >/dev/null 2>&1
  sudo systemctl restart centinela-ovs.service
  systemctl is-active centinela-ovs.service
  rm -rf /tmp/centinela-deploy'
log "Estado:"
vm "$H" 'sudo ovs-vsctl show; ip -br addr show br-exp; ip -br link show mon0'
