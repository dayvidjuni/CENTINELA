#!/usr/bin/env bash
# Pruebas de la fase 9 (API REST) — unitarias + integración real + exposición de red y permisos.
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase9"; mkdir -p "$EV"
"$ROOT/scripts/dashboard.sh" start >/dev/null

log "Pruebas unitarias del backend"
"$ROOT/.venv-api/bin/python" -m pytest "$ROOT/backend/tests" -q 2>&1 | tail -1 | save 00_unitarias.txt
res "0 Pruebas unitarias del backend" "$(grep -q 'passed' "$EV/00_unitarias.txt" && ! grep -q failed "$EV/00_unitarias.txt"; echo $?)" "$(cat "$EV/00_unitarias.txt")"

log "Integración contra la API real (autenticación, CSRF, roles, validación, datos, reportes, WebSocket)"
"$ROOT/.venv-api/bin/python" "$ROOT/scripts/test_api.py" > "$EV/01_integracion_api.log" 2>&1
tail -1 "$EV/01_integracion_api.log" | jq . > "$EV/01_integracion_api.json"
while IFS=$'\t' read -r r n d; do res "$n" "$([[ $r == PASA ]]; echo $?)" "$d"; done < <(jq -r '.[] | [.resultado, .prueba, .detalle] | @tsv' "$EV/01_integracion_api.json")

log "Exposición de red de la API y de las interfaces privadas"
{ echo "# $(date -Is)"
  vm $C "sudo ss -ltnp | grep -E ':(8090|8080|6653) '"
  echo "## Anfitrión → 192.168.150.10:8090 (directo, sin túnel)"; timeout 3 bash -c '</dev/tcp/192.168.150.10/8090' 2>/dev/null; echo "rc=$?"
  for h in $K $V; do echo "## $h → Lab-Centinela :8090/:8080/:6653"; vm $h 'for p in 8090 8080 6653; do nc -z -w2 192.168.150.10 $p; echo "$p rc=$?"; nc -z -w2 10.10.0.1 $p; echo "$p(exp) rc=$?"; done'; done
  echo "## Anfitrión → agente de Lab-Cliente :9110"; timeout 3 bash -c '</dev/tcp/192.168.150.30/9110' 2>/dev/null; echo "rc=$?"; } | save 02_exposicion_red.txt
f=$EV/02_exposicion_red.txt
abiertos=$(grep -cE 'rc=0' "$f")
res "17 API e interfaces privadas solo locales" "$([[ $abiertos == 0 ]] && grep -q '127.0.0.1:8090' "$f"; echo $?)" "8090/8080/6653 escuchan en 127.0.0.1; 0 conexiones posibles desde anfitrión, Cliente o Víctima; agente cerrado al anfitrión"

log "Base de alertas en solo lectura para la API"
vm $C "sudo -u centinela-api python3 -c \"
import sqlite3
c=sqlite3.connect('file:/var/lib/centinela/alerts/centinela-seguridad.db?mode=ro', uri=True)
print('lectura', c.execute('select count(*) from alertas').fetchone()[0])
try: c.execute('delete from alertas'); print('ESCRITURA')
except Exception as e: print('escritura rechazada:', e)
\"; sudo -u centinela-api cat /etc/centinela/agent.token >/dev/null 2>&1 && echo 'token agente legible por la API (esperado)'; sudo -u centinela-api ls /root 2>&1 | head -1" | save 03_permisos_bd.txt
res "18 La API no puede modificar la base del procesador" "$(grep -q 'escritura rechazada' "$EV/03_permisos_bd.txt" && ! grep -q '^ESCRITURA' "$EV/03_permisos_bd.txt"; echo $?)" "$(head -2 "$EV/03_permisos_bd.txt" | tr '\n' ' ')"

log "Sin Internet"
res "19 Funciona sin Internet" "$([[ $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]] && ! vm $C 'timeout 4 curl -sI https://pypi.org >/dev/null'; echo $?)" "red de gestión aislada; Lab-Centinela sin salida"
resumen "Resumen pruebas fase 9 (API REST)"
