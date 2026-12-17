#!/usr/bin/env bash
# Genera un evento BENIGNO de demostración desde Lab-Cliente (petición HTTP inocua con marcador).
#   scripts/generar_evento.sh info|advertencia|cuarentena|normal
# - info / advertencia / cuarentena: ruta /centinela-demo/<tipo> + cabecera X-Centinela-Demo
# - normal: navegación ordinaria del portal (no debe generar alertas locales)
set -uo pipefail
source "$(dirname "$0")/lib.sh"
tipo=${1:-}
case "$tipo" in
  info|advertencia|cuarentena)
    vm lab-cliente "curl -s -o /dev/null -w 'marcador $tipo → HTTP %{http_code} (%{time_total}s)\n' --max-time 5 \
      -H 'Cache-Control: no-cache' -H 'X-Centinela-Demo: $tipo' 'http://10.10.0.10/centinela-demo/$tipo?n=\$RANDOM'" ;;
  normal)
    vm lab-cliente 'for p in / /static/css/portal.css /static/js/app.js /api/health /api/courses; do
      curl -s -o /dev/null -w "navegación $p → HTTP %{http_code}\n" --max-time 5 "http://10.10.0.10$p"; done' ;;
  *) echo "uso: $0 info|advertencia|cuarentena|normal"; exit 2 ;;
esac
