#!/usr/bin/env bash
# Instalación idempotente del sensor Suricata de CENTINELA dentro de Lab-Centinela (root).
#   vm-install.sh <dir_origen>
# Usa Suricata 7.0.3 ya instalado y las reglas ET Open guardadas offline. Sin Internet.
set -euo pipefail
SRC=$1
RULES=/etc/suricata/rules/centinela
ET_TAR=/opt/centinela/offline/rules/emerging.rules.tar.gz
PY=/opt/centinela/venv-controller/bin/python   # tiene PyYAML (instalado offline)

# La instancia por defecto de Ubuntu (eth0 inexistente) queda deshabilitada y enmascarada
systemctl disable --now suricata.service >/dev/null 2>&1 || true
systemctl mask suricata.service >/dev/null 2>&1 || true
systemctl reset-failed suricata.service >/dev/null 2>&1 || true

install -d -m 755 $RULES
install -d -m 750 /var/log/suricata/centinela
install -m 644 $SRC/rules/local.rules $RULES/local.rules

# Subconjunto ET Open (solo observación) a partir del tarball local verificado
tmp=$(mktemp -d)
tar -xzf $ET_TAR -C "$tmp"
: > "$tmp/et-observacion.rules"
grep -vE '^\s*(#|$)' $SRC/config/et-observacion.txt | while read -r f; do
  cat "$tmp/rules/$f" >> "$tmp/et-observacion.rules"
done
install -m 644 "$tmp/et-observacion.rules" $RULES/et-observacion.rules
rm -rf "$tmp"

# Configuración generada desde el suricata.yaml de la distribución
$PY $SRC/config/build_config.py /etc/suricata/suricata.yaml /etc/suricata/centinela.yaml
chmod 644 /etc/suricata/centinela.yaml
suricata -T -c /etc/suricata/centinela.yaml 2>&1 | tail -3
suricata -T -c /etc/suricata/centinela.yaml >/dev/null 2>&1 && echo "Validación de configuración: OK"

install -m 644 $SRC/config/logrotate-centinela-suricata /etc/logrotate.d/centinela-suricata
logrotate -d /etc/logrotate.d/centinela-suricata >/dev/null 2>&1 && echo "logrotate: sintaxis OK"

install -m 644 $SRC/systemd/centinela-suricata.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable centinela-suricata.service >/dev/null 2>&1
systemctl restart centinela-suricata.service

# Esperar a que el motor cargue las reglas y responda por su socket de control
for _ in $(seq 90); do
  suricatasc -c uptime /run/suricata-centinela/command.socket >/dev/null 2>&1 && break; sleep 1
done
echo "centinela-suricata: $(systemctl is-active centinela-suricata)"
suricatasc -c uptime /run/suricata-centinela/command.socket
echo "reglas cargadas: $(grep -c '^alert' $RULES/local.rules) locales + $(grep -c '^alert' $RULES/et-observacion.rules) ET Open (observación)"
