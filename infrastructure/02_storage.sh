#!/usr/bin/env bash
# Pool de almacenamiento + imagen base (copia de solo lectura de la imagen descargada).
# La imagen original en offline/images NO se modifica.
set -euo pipefail
cd "$(dirname "$0")"; source ./lab.env
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
ROOT="$(cd .. && pwd)"
IMG="$ROOT/offline/images/$BASE_IMAGE_FILE"

if ! $V pool-info "$POOL_NAME" &>/dev/null; then
  echo "[pool] creando $POOL_NAME en $POOL_PATH"
  $V pool-define-as "$POOL_NAME" dir --target "$POOL_PATH" >/dev/null
  $V pool-build "$POOL_NAME" >/dev/null
fi
[[ "$($V pool-info "$POOL_NAME")" =~ State:[[:space:]]+running ]] || $V pool-start "$POOL_NAME" >/dev/null
$V pool-autostart "$POOL_NAME" >/dev/null
$V pool-refresh "$POOL_NAME" >/dev/null

if ! $V vol-info --pool "$POOL_NAME" "$BASE_VOL" &>/dev/null; then
  [[ -f "$IMG" ]] || { echo "Falta $IMG (ejecuta scripts/download_assets.sh)"; exit 1; }
  echo "[pool] subiendo imagen base ($BASE_VOL)"
  SIZE=$(stat -c %s "$IMG")
  $V vol-create-as "$POOL_NAME" "$BASE_VOL" "$SIZE" --format qcow2 >/dev/null
  $V vol-upload --pool "$POOL_NAME" "$BASE_VOL" "$IMG"
  $V pool-refresh "$POOL_NAME" >/dev/null
fi
echo "[pool] volúmenes:"; $V vol-list "$POOL_NAME"
