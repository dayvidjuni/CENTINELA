#!/usr/bin/env bash
# Cambia la red de administración entre modo aislado (demostración/offline) y NAT temporal
# (aprovisionamiento). Apaga ordenadamente las VMs del laboratorio, aplica el cambio y las arranca.
#   scripts/lab_network_mode.sh offline | online | status
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; source "$ROOT/infrastructure/lab.env"
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
SSH=(ssh -F "$ROOT/infrastructure/ssh_config" -o BatchMode=yes)

mode_now() { [[ "$($V net-dumpxml "$MGMT_NET")" == *"<forward mode='nat'"* ]] && echo online || echo offline; }
case "${1:-status}" in
  status) echo "Red $MGMT_NET: $(mode_now)"; exit 0 ;;
  offline|online) want=$1 ;;
  *) echo "uso: $0 offline|online|status"; exit 2 ;;
esac
[[ "$(mode_now)" == "$want" ]] && { echo "Ya está en modo $want"; exit 0; }

running=()
for e in "${VMS[@]}"; do
  IFS='|' read -r n _ <<<"$e"
  [[ "$($V domstate "$n" 2>/dev/null)" == running ]] && running+=("$n") && $V shutdown "$n" >/dev/null
done
for n in "${running[@]}"; do
  for _ in $(seq 60); do [[ "$($V domstate "$n")" == "shut off" ]] && break; sleep 2; done
  [[ "$($V domstate "$n")" == "shut off" ]] || { echo "$n no se apagó; abortando"; exit 1; }
done

if [[ $want == offline ]]; then "$ROOT/infrastructure/01_networks.sh" --offline; else "$ROOT/infrastructure/01_networks.sh"; fi

for n in "${running[@]}"; do $V start "$n" >/dev/null; echo "[vm] $n arrancada"; done
for e in "${VMS[@]}"; do
  IFS='|' read -r n h _ <<<"$e"
  [[ " ${running[*]} " == *" $n "* ]] || continue
  for _ in $(seq 60); do "${SSH[@]}" "$h" true 2>/dev/null && break; sleep 3; done
  "${SSH[@]}" "$h" true && echo "[ssh] $h accesible" || echo "[ssh] $h NO accesible"
done
echo "Red $MGMT_NET: $(mode_now)"
