#!/usr/bin/env bash
# Crea (idempotente) las redes libvirt de Lab-Centinela.
#   ./01_networks.sh           -> red de administración con NAT temporal
#   ./01_networks.sh --offline -> red de administración aislada (sin salida a Internet)
# No toca interfaces físicas: libvirtd crea bridges virbr-* propios.
set -euo pipefail
cd "$(dirname "$0")"; source ./lab.env
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
MODE="nat"; [[ "${1:-}" == "--offline" ]] && MODE="isolated"

hosts_xml() {
  local e n h ip mac
  for e in "${VMS[@]}"; do
    IFS='|' read -r n h _ _ _ _ ip mac _ _ _ <<<"$e"
    echo "      <host mac='$mac' name='$h' ip='$ip'/>"
  done
}

mgmt_xml() {
  local fwd=""
  [[ "$MODE" == "nat" ]] && fwd="<forward mode='nat'/>"
  cat <<EOF
<network>
  <name>$MGMT_NET</name>
  $fwd
  <bridge name='$MGMT_BRIDGE' stp='on' delay='0'/>
  <domain name='lab.local' localOnly='yes'/>
  <ip address='$MGMT_GW' netmask='255.255.255.0'>
    <dhcp>
      <range start='$MGMT_PREFIX.100' end='$MGMT_PREFIX.150'/>
$(hosts_xml)
    </dhcp>
  </ip>
</network>
EOF
}

iso_xml() { # red L2 aislada, sin IP en el anfitrión
  cat <<EOF
<network>
  <name>$1</name>
  <bridge name='$2' stp='off' delay='0'/>
</network>
EOF
}

ensure_net() { # nombre xml
  local name=$1 xml=$2 cur
  if $V net-info "$name" &>/dev/null; then
    cur=$($V net-dumpxml --inactive "$name")
    local want_fwd=no have_fwd=no
    grep -q "<forward mode='nat'" <<<"$xml" && want_fwd=yes
    grep -q "<forward mode='nat'" <<<"$cur" && have_fwd=yes
    if [[ "$want_fwd" != "$have_fwd" ]]; then
      echo "[net] $name: cambiando modo (nat=$want_fwd)"
      $V net-destroy "$name" &>/dev/null || true
      $V net-undefine "$name" >/dev/null
      $V net-define <(echo "$xml") >/dev/null
    else
      echo "[net] $name: ya existe"
    fi
  else
    echo "[net] $name: creando"
    $V net-define <(echo "$xml") >/dev/null
  fi
  $V net-autostart "$name" >/dev/null
  [[ "$($V net-info "$name")" =~ Active:[[:space:]]+yes ]] || $V net-start "$name" >/dev/null
}

ensure_net "$MGMT_NET" "$(mgmt_xml)"
ensure_net "$EXPV_NET" "$(iso_xml "$EXPV_NET" "$EXPV_BRIDGE")"
ensure_net "$EXPC_NET" "$(iso_xml "$EXPC_NET" "$EXPC_BRIDGE")"
echo "[net] modo administración: $MODE"
$V net-list --all | grep -E 'centinela|Name'
