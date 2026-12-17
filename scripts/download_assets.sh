#!/usr/bin/env bash
# Descarga (reanudable e idempotente) todos los recursos offline del proyecto y los verifica.
# No requiere sudo. Uso: scripts/download_assets.sh [all|image|node|rules|wheels|npm|hostdeb]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
OFF="$ROOT/offline"; CK="$OFF/checksums"
mkdir -p "$OFF"/{images,deb/host,deb/vm,wheels/controller,wheels/api,npm,rules,checksums,node}
PY=/usr/bin/python3.12
NODE_VERSION="v26.15.0"
UBU_BASE="https://cloud-images.ubuntu.com/releases/noble/release"
UBU_IMG="ubuntu-24.04-server-cloudimg-amd64.img"
ET_URL="https://rules.emergingthreats.net/open/suricata-7.0.3"
UBU_KEY="D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81"   # UEC Image Automatic Signing Key
what="${1:-all}"

image() {
  wget -q -N -P "$CK" "$UBU_BASE/SHA256SUMS" "$UBU_BASE/SHA256SUMS.gpg"
  if [[ ! -f "$OFF/images/$UBU_IMG" ]] || ! (cd "$OFF/images" && grep " \*$UBU_IMG\$" "$CK/SHA256SUMS" | sed 's/\*//' | sha256sum -c --quiet -); then
    chmod u+w "$OFF/images/$UBU_IMG" 2>/dev/null || true
    wget -c --progress=dot:giga -P "$OFF/images" "$UBU_BASE/$UBU_IMG"
  fi
  (cd "$OFF/images" && grep " \*$UBU_IMG\$" "$CK/SHA256SUMS" | sed 's/\*//' | sha256sum -c -)
  chmod a-w "$OFF/images/$UBU_IMG"
  gpg --list-keys "$UBU_KEY" &>/dev/null || gpg --keyserver hkps://keyserver.ubuntu.com --recv-keys "$UBU_KEY"
  gpg --export "$UBU_KEY" > "$CK/ubuntu-cloudimg-signing-key.gpg"
  LC_ALL=C gpg --verify "$CK/SHA256SUMS.gpg" "$CK/SHA256SUMS" 2>&1 | grep 'Good signature'
}

node() {
  local f="node-$NODE_VERSION-linux-x64.tar.xz"
  wget -q -N -O "$CK/node-SHASUMS256.txt" "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt"
  wget -q -c -P "$OFF/node" "https://nodejs.org/dist/$NODE_VERSION/$f"
  (cd "$OFF/node" && grep " $f\$" "$CK/node-SHASUMS256.txt" | sha256sum -c -)
}

rules() {
  wget -q -N -P "$OFF/rules" "$ET_URL/emerging.rules.tar.gz" "$ET_URL/emerging.rules.tar.gz.md5"
  (cd "$OFF/rules" && echo "$(cat emerging.rules.tar.gz.md5)  emerging.rules.tar.gz" | md5sum -c -)
}

wheels() {
  local pair n d
  for pair in controller:controller api:backend; do
    n=${pair%%:*}; d=${pair##*:}
    local venv="$ROOT/.venv-dl-$n"
    [[ -x "$venv/bin/pip" ]] || $PY -m venv "$venv"
    "$venv/bin/pip" install -q --upgrade pip wheel
    local req="$ROOT/$d/requirements.lock"; [[ -f "$req" ]] || req="$ROOT/$d/requirements.in"
    "$venv/bin/pip" download -q -d "$OFF/wheels/$n" -r "$req" pip wheel setuptools
    # Compilar a wheel cualquier sdist (p. ej. ovs) para instalar offline sin compilar
    for s in "$OFF/wheels/$n"/*.tar.gz; do
      [[ -e "$s" ]] || continue
      "$venv/bin/pip" wheel -q --no-deps -w "$OFF/wheels/$n" "$s"
    done
    rm -rf "$venv"
    echo "wheels/$n: $(ls "$OFF/wheels/$n" | wc -l) archivos"
  done
}

npm_deps() {
  [[ -x "$ROOT/.tools/node/bin/node" ]] || { mkdir -p "$ROOT/.tools"; tar -xJf "$OFF/node/node-$NODE_VERSION-linux-x64.tar.xz" -C "$ROOT/.tools"; mv "$ROOT/.tools/node-$NODE_VERSION-linux-x64" "$ROOT/.tools/node"; }
  (cd "$ROOT/frontend" && PATH="$ROOT/.tools/node/bin:$PATH" npm ci)
}

hostdeb() { # solo los paquetes del anfitrión que falten
  local need=() p
  for p in cloud-image-utils qemu-utils virtinst libvirt-clients libvirt-daemon-system openvswitch-switch \
           python3-venv python3-pip curl wget git jq unzip genisoimage; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || need+=("$p")
  done
  if ((${#need[@]})); then
    echo "Faltan en el anfitrión: ${need[*]}"
    (cd "$OFF/deb/host" && apt-get download $(apt-cache depends --recurse --no-recommends --no-suggests \
       --no-conflicts --no-breaks --no-replaces --no-enhances "${need[@]}" | grep '^\w' | sort -u | \
       while read -r d; do dpkg-query -W -f='${Status}' "$d" 2>/dev/null | grep -q 'ok installed' || echo "$d"; done))
  else
    echo "Anfitrión: no falta ningún paquete"
  fi
}

case "$what" in
  all) image; node; rules; wheels; npm_deps; hostdeb ;;
  image) image ;; node) node ;; rules) rules ;; wheels) wheels ;; npm) npm_deps ;; hostdeb) hostdeb ;;
  *) echo "uso: $0 [all|image|node|rules|wheels|npm|hostdeb]"; exit 2 ;;
esac
