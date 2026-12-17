# Utilidades comunes de las baterías de prueba (source scripts/lib_test.sh, desde bash).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
export LC_NUMERIC=C
C=lab-centinela; V=lab-victima; K=lab-cliente
RES=(); ok=0; ko=0
res() {  # nombre condición(0=pasa) detalle
  if [[ $2 == 0 ]]; then pass "$1 — $3"; RES+=("PASA  | $1 | $3"); ok=$((ok + 1))
  else nopass "$1 — $3"; RES+=("FALLA | $1 | $3"); ko=$((ko + 1)); fi
}
save() { sed 's/\x1b\[[0-9;]*m//g' > "$EV/$1"; }
resumen() {  # título → escribe resumen_pruebas.txt y devuelve 0 si todo pasa
  { echo "# $1 — $(date -Is)"; printf '%s\n' "${RES[@]}"; echo "Total: $ok pasan, $ko fallan"; } | tee "$EV/resumen_pruebas.txt"
  ((ko == 0))
}
api() { vm $C "curl -s --max-time 4 http://127.0.0.1:8080$1"; }
api_post() {  # ruta json
  vm $C "T=\$(sudo cat /etc/centinela/controller-api.token); curl -s -w '\n%{http_code}' --max-time 4 -X POST \
    -H \"X-Centinela-Token: \$T\" -H 'Content-Type: application/json' -d '$2' http://127.0.0.1:8080$1"
}
cli() { vm $C "cd /opt/centinela/alerts && sudo CENTINELA_ALERTS_CONFIG=/etc/centinela/alerts.yaml /opt/centinela/venv-alerts/bin/python -m centinela_alerts.cli $*"; }
db() { vm $C "sudo sqlite3 -json /var/lib/centinela/alerts/centinela-seguridad.db \"$1\""; }
vm_now() { vm $C 'date -u +%Y-%m-%dT%H:%M:%S.%3N'; }          # UTC: para la BD de seguridad
vm_now_local() { vm $C 'date +%Y-%m-%dT%H:%M:%S'; }            # hora local: para comparar con eve.json
portal_code() { vm $K "curl -s -o /dev/null -w '%{http_code}' --max-time ${1:-3} -H 'Cache-Control: no-cache' 'http://10.10.0.10/api/health?t=\$RANDOM'" 2>/dev/null || true; }
q_active() { api /v1/quarantines | jq '.active|length'; }
flows200() { vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp' | grep -c 'priority=200'; }
esperar() {  # segundos comando… → espera a que el comando tenga éxito
  local t=$1 i; shift
  for ((i = 0; i < t * 4; i++)); do "$@" && return 0; sleep 0.25; done; return 1
}
alerta_desde() {  # sid desde → JSON de la primera alerta procesada con ese SID desde la fecha
  db "SELECT * FROM alertas WHERE sid=$1 AND fecha_ingesta_utc>='$2' AND estado!='pendiente' ORDER BY fecha_ingesta_utc LIMIT 1" | jq -c '.[0] // empty'
}
esperar_alerta() { local a; for _ in $(seq 40); do a=$(alerta_desde "$1" "$2"); [[ -n $a ]] && { echo "$a"; return 0; }; sleep 0.25; done; return 1; }
asegurar_sin_cuarentena() {
  [[ "$(q_active)" != 0 ]] && "$ROOT/scripts/cuarentena.sh" restaurar >/dev/null
  esperar 10 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; portal_code) == 200 ]]"
}
