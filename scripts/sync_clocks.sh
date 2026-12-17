#!/usr/bin/env bash
# Sincroniza el reloj de las VMs con el del anfitrión, sin NTP ni Internet.
#
# El agente QEMU de Ubuntu no admite guest-set-time (falta hwclock), así que:
#  1. se abre una conexión SSH persistente (latencia de pocos ms);
#  2. se mide el desfase con el método del punto medio: desfase = t_vm − (t0 + t1)/2;
#  3. la propia VM corrige su reloj restándose el desfase (date -s), sin depender de la latencia.
# Necesario para medir tiempos entre VMs (marcador en Lab-Cliente → aislamiento en Lab-Centinela).
set -uo pipefail
export LC_ALL=C   # decimales con punto (el anfitrión usa coma en es_PE)
source "$(dirname "$0")/lib.sh"
SOCKDIR=$(mktemp -d); trap 'rm -rf "$SOCKDIR"' EXIT

medir() {  # host sock → "desfase_s rtt_ms" (mejor de 5 muestras: la de menor RTT)
  local best_rtt=999999 best_off=0 a v b rtt
  for _ in 1 2 3 4 5; do
    a=$(date +%s.%N); v=$(ssh -F "$SSH_CFG" -S "$2" "$1" 'date +%s.%N'); b=$(date +%s.%N)
    rtt=$(awk -v a=$a -v b=$b 'BEGIN{printf "%.3f", (b-a)*1000}')
    if awk -v r=$rtt -v m=$best_rtt 'BEGIN{exit !(r<m)}'; then
      best_rtt=$rtt; best_off=$(awk -v a=$a -v b=$b -v v=$v 'BEGIN{printf "%.6f", v-(a+b)/2}')
    fi
  done
  echo "$best_off $best_rtt"
}

for h in lab-centinela lab-victima lab-cliente; do
  s="$SOCKDIR/$h"
  ssh -F "$SSH_CFG" -o BatchMode=yes -M -S "$s" -fN "$h" || { echo "  $h: sin SSH"; continue; }
  read -r off rtt < <(medir "$h" "$s")
  ssh -F "$SSH_CFG" -S "$s" "$h" "sudo date -s \"@\$(echo \"\$(date +%s.%N) - ($off)\" | bc -l)\" >/dev/null"
  read -r off2 rtt2 < <(medir "$h" "$s")
  printf '  %-14s desfase %+8.3f s → %+7.3f s tras sincronizar (RTT %s ms)\n' "$h" "$off" "$off2" "$rtt2"
  ssh -F "$SSH_CFG" -S "$s" -O exit "$h" 2>/dev/null
done
