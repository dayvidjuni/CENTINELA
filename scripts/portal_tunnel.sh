#!/usr/bin/env bash
# Túnel para ver el Portal Académico en el navegador del ANFITRIÓN sin crear rutas alternativas:
#
#   navegador → 127.0.0.1:8088 (anfitrión) ─SSH por mgmt→ Lab-Cliente ─exp0→ br-exp (OpenFlow,
#   espejo Suricata) → Lab-Victima 10.10.0.10:80
#
# El tráfico al portal SIEMPRE sale de Lab-Cliente por la red experimental, así que si CENTINELA
# aísla a Lab-Cliente, el túnel deja de funcionar (comportamiento correcto para la demostración).
# Solo escucha en 127.0.0.1 del anfitrión (no se expone a la red física).
#   scripts/portal_tunnel.sh start|stop|status [puerto_local]
set -uo pipefail
source "$(dirname "$0")/lib.sh"
PORT=${2:-8088}
SOCK="$ROOT/infrastructure/secrets/portal-tunnel.sock"

case "${1:-status}" in
  start)
    if ssh -F "$SSH_CFG" -S "$SOCK" -O check lab-cliente 2>/dev/null; then
      echo "El túnel ya está activo: http://127.0.0.1:$PORT/"; exit 0; fi
    ssh -F "$SSH_CFG" -o BatchMode=yes -o ExitOnForwardFailure=yes -M -S "$SOCK" -f -N \
        -L "127.0.0.1:$PORT:10.10.0.10:80" lab-cliente || { echo "No se pudo abrir el túnel"; exit 1; }
    sleep 1
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:$PORT/api/health")
    echo "Túnel activo → abre en el navegador: http://127.0.0.1:$PORT/   (health HTTP $code)"
    ;;
  stop)
    ssh -F "$SSH_CFG" -S "$SOCK" -O exit lab-cliente 2>/dev/null && echo "Túnel cerrado" || echo "No había túnel activo"
    ;;
  status)
    if ssh -F "$SSH_CFG" -S "$SOCK" -O check lab-cliente 2>/dev/null; then echo "Túnel activo en http://127.0.0.1:$PORT/"
    else echo "Túnel inactivo (scripts/portal_tunnel.sh start)"; fi
    ;;
  *) echo "uso: $0 start|stop|status [puerto_local]"; exit 2 ;;
esac
