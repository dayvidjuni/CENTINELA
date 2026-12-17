#!/usr/bin/env bash
# Acceso local a CENTINELA desde el anfitrión.
#
#   scripts/dashboard.sh start         abre el túnel administrativo y muestra la dirección
#   scripts/dashboard.sh stop          cierra el túnel
#   scripts/dashboard.sh status        estado del túnel y de la API
#   scripts/dashboard.sh credenciales  muestra las credenciales de demostración (solo en esta terminal)
#   scripts/dashboard.sh abrir         start + abre Firefox
#
# Recorrido: navegador → 127.0.0.1:8090 (anfitrión) ─SSH por la red de ADMINISTRACIÓN→ Lab-Centinela
# 127.0.0.1:8090. No pasa por Lab-Cliente: el panel sigue disponible durante una cuarentena.
# Solo escucha en 127.0.0.1 del anfitrión.
set -uo pipefail
source "$(dirname "$0")/lib.sh"
PORT=8090
SOCK="$ROOT/infrastructure/secrets/dashboard-tunnel.sock"
URL="http://127.0.0.1:$PORT/"
activo() { ssh -F "$SSH_CFG" -S "$SOCK" -O check lab-centinela 2>/dev/null; }

case "${1:-status}" in
  start|abrir)
    if ! activo; then
      ssh -F "$SSH_CFG" -o BatchMode=yes -o ExitOnForwardFailure=yes -M -S "$SOCK" -f -N \
          -L "127.0.0.1:$PORT:127.0.0.1:$PORT" lab-centinela || { echo "No se pudo abrir el túnel (¿puerto $PORT ocupado?)"; exit 1; }
      sleep 1
    fi
    s=$(curl -s --max-time 4 "${URL}api/salud")
    echo "CENTINELA disponible en: $URL   (API: $s)"
    echo "Credenciales de demostración: scripts/dashboard.sh credenciales"
    if [[ $1 == abrir ]]; then (firefox "$URL" >/dev/null 2>&1 &); fi
    ;;
  stop)
    ssh -F "$SSH_CFG" -S "$SOCK" -O exit lab-centinela 2>/dev/null && echo "Túnel de CENTINELA cerrado" || echo "No había túnel activo" ;;
  status)
    if activo; then echo "Túnel activo → $URL · API: $(curl -s --max-time 4 "${URL}api/salud")"; else echo "Túnel inactivo (scripts/dashboard.sh start)"; fi
    vm lab-centinela 'echo "Servicio centinela-api: $(systemctl is-active centinela-api)"' ;;
  credenciales)
    for u in admin observador; do
      f="$ROOT/infrastructure/secrets/dashboard_$u.password"
      [[ -s $f ]] && printf '  %-11s %s   (%s)\n' "$u" "$(cat "$f")" "$([[ $u == admin ]] && echo 'administrador: puede ejecutar acciones' || echo 'solo lectura')"
    done
    echo "  (Guardadas solo en infrastructure/secrets/, excluido de Git; la VM guarda únicamente el hash.)" ;;
  *) echo "uso: $0 start|stop|status|credenciales|abrir"; exit 2 ;;
esac
