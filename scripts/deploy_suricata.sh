#!/usr/bin/env bash
# Despliega (idempotente) el sensor Suricata en Lab-Centinela, sobre mon0. Sin Internet.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
H=lab-centinela
log "Copiando configuración de Suricata a $H"
vm "$H" 'rm -rf /tmp/suricata-deploy'
vm_push "$H" /tmp/suricata-deploy suricata/rules suricata/config suricata/systemd suricata/deploy
log "Instalando y validando (puede tardar ~1 min en cargar las reglas)"
vm "$H" 'sudo bash /tmp/suricata-deploy/suricata/deploy/vm-install.sh /tmp/suricata-deploy/suricata && rm -rf /tmp/suricata-deploy'
