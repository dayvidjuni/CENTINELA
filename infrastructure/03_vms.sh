#!/usr/bin/env bash
# Crea (idempotente) las tres VMs con cloud-init (NoCloud) sobre discos QCOW2 delta
# que usan la imagen base como backing file (la imagen original no se modifica).
#   ./03_vms.sh            -> crea las VMs que falten
#   ./03_vms.sh --render   -> solo genera los seeds cloud-init en infrastructure/build/
set -euo pipefail
cd "$(dirname "$0")"; source ./lab.env
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
ROOT="$(cd .. && pwd)"
BUILD="$ROOT/infrastructure/build"; mkdir -p "$BUILD"
PUB="$(cat "$ROOT/infrastructure/secrets/id_ed25519.pub")"
PWHASH="$(openssl passwd -6 -salt "$(openssl rand -hex 8)" "$(cat "$ROOT/infrastructure/secrets/console_password")")"
TZ_HOST="$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)"

hosts_lines() {
  local e n h ip ipe
  for e in "${VMS[@]}"; do
    IFS='|' read -r n h _ _ _ _ ip _ _ _ ipe <<<"$e"
    echo "  - echo '$ip $h $h.lab.local' >> /etc/hosts"
    echo "  - echo '$ipe $h-exp' >> /etc/hosts"
  done
}

render() { # nombre hostname rol ip_mgmt mac_mgmt mac_exp ip_exp
  local name=$1 host=$2 role=$3 ip=$4 mac=$5 macx=$6 ipx=$7 d="$BUILD/$1"
  mkdir -p "$d"
  local pkgs
  pkgs=$(cat "$ROOT/cloud-init/packages/common.txt" "$ROOT/cloud-init/packages/$role.txt" | sort -u | sed 's/^/  - /')
  cat >"$d/user-data" <<EOF
#cloud-config
hostname: $host
fqdn: $host.lab.local
manage_etc_hosts: localhost
timezone: $TZ_HOST
users:
  - name: $VM_USER
    gecos: Administrador Lab-Centinela
    groups: [sudo, adm]
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    lock_passwd: false
    passwd: "$PWHASH"
    ssh_authorized_keys:
      - $PUB
ssh_pwauth: false
write_files:
  - path: /etc/apt/apt.conf.d/99centinela-keep-debs
    content: |
      Binary::apt::APT::Keep-Downloaded-Packages "true";
      APT::Keep-Downloaded-Packages "true";
  - path: /etc/centinela/role
    content: "$role\n"
package_update: true
package_upgrade: false
packages:
$pkgs
runcmd:
$(hosts_lines)
  - systemctl enable --now qemu-guest-agent
$( [[ $role == centinela ]] && echo "  - systemctl disable --now suricata || true" )
  - date -Is > /var/lib/centinela-provisioned
final_message: "Lab-Centinela [$role] aprovisionado tras \$UPTIME s"
EOF
  echo "instance-id: $host-v1" >"$d/meta-data"; echo "local-hostname: $host" >>"$d/meta-data"
  {
    echo "network:"
    echo "  version: 2"
    echo "  ethernets:"
    echo "    mgmt0:"
    echo "      match: {macaddress: \"$mac\"}"
    echo "      set-name: mgmt0"
    echo "      addresses: [$ip/24]"
    echo "      routes: [{to: default, via: $MGMT_GW}]"
    echo "      nameservers: {addresses: [$MGMT_GW], search: [lab.local]}"
    if [[ $role == centinela ]]; then
      echo "    expv0:"; echo "      match: {macaddress: \"$CENT_EXPV_MAC\"}"; echo "      set-name: expv0"; echo "      optional: true"
      echo "    expc0:"; echo "      match: {macaddress: \"$CENT_EXPC_MAC\"}"; echo "      set-name: expc0"; echo "      optional: true"
    else
      echo "    exp0:"; echo "      match: {macaddress: \"$macx\"}"; echo "      set-name: exp0"
      echo "      addresses: [$ipx/24]"
    fi
  } >"$d/network-config"
  cloud-localds -N "$d/network-config" "$d/seed.iso" "$d/user-data" "$d/meta-data"
}

ensure_vol_upload() { # vol fichero
  if $V vol-info --pool "$POOL_NAME" "$1" &>/dev/null; then $V vol-delete --pool "$POOL_NAME" "$1" >/dev/null; fi
  $V vol-create-as "$POOL_NAME" "$1" "$(stat -c %s "$2")" --format raw >/dev/null
  $V vol-upload --pool "$POOL_NAME" "$1" "$2"
}

for e in "${VMS[@]}"; do
  IFS='|' read -r name host ram cpu disk role ip mac xnet macx ipx <<<"$e"
  render "$name" "$host" "$role" "$ip" "$mac" "$macx" "$ipx"
  [[ "${1:-}" == "--render" ]] && { echo "[vm] $name: seed generado"; continue; }
  if $V dominfo "$name" &>/dev/null; then echo "[vm] $name: ya existe"; continue; fi

  disk_vol="${host}.qcow2"; seed_vol="${host}-seed.iso"
  if ! $V vol-info --pool "$POOL_NAME" "$disk_vol" &>/dev/null; then
    $V vol-create-as "$POOL_NAME" "$disk_vol" "${disk}G" --format qcow2 \
      --backing-vol "$BASE_VOL" --backing-vol-format qcow2 >/dev/null
  fi
  ensure_vol_upload "$seed_vol" "$BUILD/$name/seed.iso"

  nets=(--network "network=$MGMT_NET,mac=$mac,model=virtio")
  xml=()
  if [[ $role == centinela ]]; then
    nets+=(--network "network=$EXPV_NET,mac=$CENT_EXPV_MAC,model=virtio"
           --network "network=$EXPC_NET,mac=$CENT_EXPC_MAC,model=virtio")
  else
    nets+=(--network "network=$xnet,mac=$macx,model=virtio")
    # Víctima y Cliente no pueden hablar entre sí por la red de administración
    xml=(--xml "./devices/interface[1]/port/@isolated=yes")
  fi
  echo "[vm] $name: creando (${ram}MB, ${cpu} vCPU, ${disk}GB)"
  virt-install --connect "$LIBVIRT_URI" --name "$name" --memory "$ram" --vcpus "$cpu" \
    --cpu host-passthrough --osinfo "$OS_VARIANT" --import \
    --disk "vol=$POOL_NAME/$disk_vol,bus=virtio" \
    --disk "vol=$POOL_NAME/$seed_vol,device=cdrom" \
    "${nets[@]}" "${xml[@]}" \
    --graphics none --console pty,target_type=serial \
    --channel unix,target.type=virtio,target.name=org.qemu.guest_agent.0 \
    --noautoconsole
done
$V list --all
