#!/usr/bin/env bash
# CENTINELA — Demostración de seguridad REAL dentro del laboratorio aislado.
#
#   scripts/demo_seguridad.sh [--paso-a-paso] [--duracion 15|30|60|120] [--sin-tunel]
#
# Secuencia: estado → portal OK → evento informativo → portal OK → advertencia → portal OK →
# marcador autorizado de cuarentena → alerta real de Suricata → procesamiento → flujos OpenFlow →
# portal NO responde desde Lab-Cliente → administración disponible → cuenta regresiva →
# recuperación automática → portal OK → resumen de tiempos.
#
# Seguridad: si la demostración se interrumpe (Ctrl+C, error), una trampa restaura manualmente a
# Lab-Cliente. Aunque todo fallara, los flujos de cuarentena expiran solos en el switch
# (hard_timeout ≤ 120 s). Solo se usan peticiones HTTP inocuas con marcadores de laboratorio.
set -uo pipefail
export LC_NUMERIC=C
source "$(dirname "$0")/lib.sh"
C=lab-centinela; K=lab-cliente
PASO=0; DUR=""; TUNEL=1
while (($#)); do
  case "$1" in
    --paso-a-paso) PASO=1 ;;
    --duracion) DUR=${2:-}; shift ;;
    --sin-tunel) TUNEL=0 ;;
    *) echo "uso: $0 [--paso-a-paso] [--duracion 15|30|60|120] [--sin-tunel]"; exit 2 ;;
  esac; shift
done
[[ -z "$DUR" || "$DUR" =~ ^(15|30|60|120)$ ]] || { echo "Duración permitida: 15, 30, 60 o 120"; exit 2; }

B=$'\e[1m'; G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; Cy=$'\e[36m'; N=$'\e[0m'
n=0; RESUMEN=(); FALLOS=0
# Con BUF=1 la salida se acumula: las verificaciones críticas (pasos 8-12) se ejecutan SIN pausas
# justo después del marcador y luego se presentan; así el ritmo del expositor no las altera.
BUF=0; OUTBUF=()
emit() { if ((BUF)); then OUTBUF+=("$1"); else printf '%s' "$1"; fi; }
paso() { n=$((n + 1)); emit "$(printf '\n%s━━ Paso %d. %s%s\n' "$B$Cy" "$n" "$*" "$N")"$'\n'; }
ok()   { emit "$(printf '   %s✔ %s%s' "$G" "$*" "$N")"$'\n'; RESUMEN+=("✔ $*"); }
mal()  { emit "$(printf '   %s✘ %s%s' "$R" "$*" "$N")"$'\n'; RESUMEN+=("✘ $*"); FALLOS=$((FALLOS + 1)); }
info() { emit "   $*"$'\n'; }
corte() { if ((BUF)); then OUTBUF+=("__PAUSA__"); else pausa; fi; }
volcar() { local l; BUF=0; for l in "${OUTBUF[@]}"; do [[ $l == __PAUSA__ ]] && pausa || printf '%s' "$l"; done; OUTBUF=(); }
# DEMO_PAUSA_SIMULADA=N (solo pruebas): en modo paso a paso espera N s en lugar de leer Enter
pausa() {
  ((PASO)) || return 0
  if [[ -n "${DEMO_PAUSA_SIMULADA:-}" ]]; then sleep "$DEMO_PAUSA_SIMULADA"; return 0; fi
  read -rp "   ${Y}[Enter] para continuar…${N}" _ </dev/tty; true
}
now() { date +%s.%N; }
ms() { awk -v a="$1" -v b="$2" 'BEGIN{printf "%.0f", (b-a)*1000}'; }

# Comprobación del portal desde Lab-Cliente con una petición NUEVA (sin caché)
portal() {
  vm $K "curl -s -o /dev/null -w '%{http_code}' --max-time ${1:-3} -H 'Cache-Control: no-cache' \
    -H 'Pragma: no-cache' 'http://10.10.0.10/api/health?demo=\$RANDOM\$RANDOM'" 2>/dev/null || true
}
api() { vm $C "curl -s --max-time 3 http://127.0.0.1:8080$1"; }
alerts_json() { vm $C "cd /opt/centinela/alerts && sudo CENTINELA_ALERTS_CONFIG=/etc/centinela/alerts.yaml \
  /opt/centinela/venv-alerts/bin/python -m centinela_alerts.cli recientes 10 --json"; }
marcador() {  # imprime la hora (reloj de Lab-Cliente) en que se envía el marcador
  vm $K "t=\$(date +%s.%N); curl -s -o /dev/null --max-time 3 -H 'Cache-Control: no-cache' \
    -H 'X-Centinela-Demo: $1' 'http://10.10.0.10/centinela-demo/$1?demo=\$RANDOM'; echo \$t"
}
espera_alerta() {  # sid desde_utc → JSON de la alerta procesada (o vacío)
  local i a
  for i in $(seq 40); do
    a=$(alerts_json | jq -c --arg d "$2" "[.[] | select(.sid==$1 and .fecha_ingesta_utc>=\$d and .estado!=\"pendiente\")][0] // empty")
    [[ -n $a ]] && { echo "$a"; return 0; }
    sleep 0.25
  done
  return 1
}

# ---- Monitor INDEPENDIENTE de conectividad (se ejecuta dentro de Lab-Cliente)
# Sondea el portal cada 0,1 s (timeouts de 0,3/0,5 s) y anota "hora_epoch código" en un fichero.
# No depende de las pausas del expositor, de SSH ni del anfitrión: las métricas experimentales
# (interrupción y recuperación efectivas) se calculan SOLO con estos datos y los del controlador.
MON_LOG=/tmp/centinela-monitor.log
monitor_iniciar() {  # segundos máximos
  vm $K "cat > /tmp/centinela-monitor.sh <<'MON'
#!/bin/bash
end=\$(( \$(date +%s) + \$1 )); fallo=0; ok=0
while [ \$(date +%s) -lt \$end ]; do
  t=\$(date +%s.%N)
  c=\$(curl -s -o /dev/null -w '%{http_code}' --connect-timeout 0.3 --max-time 0.5 \"http://10.10.0.10/api/health?m=\$RANDOM\")
  echo \"\$t \$c\"
  if [ \"\$c\" != 200 ]; then fallo=1; elif [ \$fallo = 1 ]; then ok=\$((ok+1)); [ \$ok -ge 10 ] && break; fi
  sleep 0.1
done
MON
  rm -f $MON_LOG; nohup bash /tmp/centinela-monitor.sh $1 > $MON_LOG 2>/dev/null &"
}
# Devuelve "primera_falla primer_ok_tras_falla ultima_falla sondeos" (epoch, reloj de Lab-Cliente)
monitor_resultado() {
  vm $K "cat $MON_LOG" | awk '$2!="200" && !f {f=$1} $2!="200" {lf=$1} $2=="200" && f && !o {o=$1} END {print (f?f:"-"), (o?o:"-"), (lf?lf:"-"), NR}'
}

DUR_ORIG=""
CUARENTENA_INICIADA=0
limpieza() {
  local code=$?
  if ((CUARENTENA_INICIADA)) && [[ "$(api /v1/quarantines | jq '.active|length')" != "0" ]]; then
    printf '\n%s⚠ Demostración interrumpida: restaurando Lab-Cliente manualmente…%s\n' "$Y" "$N"
    "$ROOT/scripts/cuarentena.sh" restaurar
  fi
  [[ -n "$DUR_ORIG" ]] && "$ROOT/scripts/cuarentena.sh" duracion "$DUR_ORIG" >/dev/null
  exit $code
}
trap limpieza EXIT
trap 'exit 130' INT TERM

printf '%s\n' "${B}╔══════════════════════════════════════════════════════════════════╗"
printf '%s\n' "║   CENTINELA · Demostración de detección y respuesta automática    ║"
printf '%s\n' "╚══════════════════════════════════════════════════════════════════╝${N}"
info "Laboratorio aislado, sin Internet. Solo tráfico HTTP inocuo con marcadores de laboratorio."
if [[ -n "$DUR" ]]; then
  DUR_ORIG=$(vm $C "grep -oP '^quarantine_duration_s: \K[0-9]+' /etc/centinela/alerts.yaml")
  "$ROOT/scripts/cuarentena.sh" duracion "$DUR" >/dev/null; sleep 2
fi
info "Sincronizando relojes de las VMs con el anfitrión (agente QEMU, sin red):"
"$ROOT/scripts/sync_clocks.sh" | sed 's/^/ /'
DURACION=$(vm $C "grep -oP '^quarantine_duration_s: \K[0-9]+' /etc/centinela/alerts.yaml")
info "Duración de la cuarentena: ${B}${DURACION}s${N}"
if ((TUNEL)); then
  "$ROOT/scripts/portal_tunnel.sh" start >/dev/null 2>&1
  info "Observa en Firefox: ${B}http://127.0.0.1:8088/${N} (indicador «Servicio disponible», se actualiza cada 5 s)"
fi
pausa

# ---------------------------------------------------------------------------------------------
paso "Estado inicial de los servicios"
vm $C 'for s in centinela-ovs centinela-controller centinela-suricata centinela-alerts; do
  printf "   %-22s %s\n" $s "$(systemctl is-active $s)"; done' | tee /dev/stderr 2>/dev/null | grep -qv active && \
  mal "algún servicio no está activo" || ok "OVS, controlador, Suricata y procesador activos"
activas=$(api /v1/quarantines | jq '.active|length')
[[ $activas == 0 ]] && ok "sin cuarentenas activas" || mal "había $activas cuarentenas activas"
pausa

paso "El portal académico responde desde Lab-Cliente (red experimental)"
c=$(portal); [[ $c == 200 ]] && ok "portal disponible (HTTP $c)" || mal "portal no responde (HTTP $c)"
pausa

paso "Evento INFORMATIVO benigno"
desde=$(vm $C 'date -u +%Y-%m-%dT%H:%M:%S.%3N')
marcador info >/dev/null
if a=$(espera_alerta 9100001 "$desde"); then
  ok "alerta SID 9100001 · severidad $(jq -r .severidad <<<"$a") · estado $(jq -r .estado <<<"$a") · $(jq -r .resultado <<<"$a")"
else mal "no se registró la alerta informativa"; fi
pausa

paso "El portal sigue disponible"
c=$(portal); [[ $c == 200 ]] && ok "portal disponible (HTTP $c): un evento informativo no aísla" || mal "portal no responde (HTTP $c)"
pausa

paso "Evento de ADVERTENCIA benigno"
desde=$(vm $C 'date -u +%Y-%m-%dT%H:%M:%S.%3N')
marcador advertencia >/dev/null
if a=$(espera_alerta 9100002 "$desde"); then
  ok "alerta SID 9100002 · severidad $(jq -r .severidad <<<"$a") · estado $(jq -r .estado <<<"$a") · revisión=$(jq -r .revision <<<"$a")"
else mal "no se registró la advertencia"; fi
pausa

paso "El portal sigue disponible"
c=$(portal); [[ $c == 200 ]] && ok "portal disponible (HTTP $c): una advertencia solo se marca para revisión" || mal "portal no responde (HTTP $c)"
pausa

paso "Marcador AUTORIZADO de cuarentena desde Lab-Cliente"
monitor_iniciar $((DURACION + 120))
info "monitor independiente de conectividad iniciado en Lab-Cliente (sondeo cada 0,1 s)"
sleep 1
desde=$(vm $C 'date -u +%Y-%m-%dT%H:%M:%S.%3N')
T_HOST_MARCADOR=$(now)
CUARENTENA_INICIADA=1
T_MARCADOR=$(marcador cuarentena)
info "marcador enviado (reloj de Lab-Cliente: $(date -d @"${T_MARCADOR%.*}" +%H:%M:%S))"
((PASO)) && info "(los pasos 8-12 se verifican ahora mismo y se presentan a continuación)"
BUF=1

paso "Alerta real de Suricata"
if A=$(espera_alerta 9100003 "$desde"); then
  ok "Suricata detectó SID 9100003 «$(jq -r .descripcion <<<"$A")»"
  info "origen $(jq -r .ip_origen <<<"$A") ($(jq -r .mac_origen <<<"$A")) → $(jq -r .ip_destino <<<"$A"):$(jq -r .puerto_destino <<<"$A")  ruta $(jq -r .http_ruta <<<"$A")"
else mal "no se detectó el marcador de cuarentena"; A='{}'; fi
corte

paso "Procesamiento de la alerta"
[[ $(jq -r .estado <<<"$A") == mitigada ]] && ok "estado «mitigada» · acción $(jq -r .accion <<<"$A") $(jq -r .accion_duracion_s <<<"$A")s · procesada en $(jq -r .tiempo_procesamiento_ms <<<"$A") ms" \
  || mal "resultado: $(jq -r .resultado <<<"$A")"
info "$(jq -r .resultado <<<"$A")"
corte

paso "Política OpenFlow aplicada en br-exp"
FL=$(vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp' | grep 'priority=200')
if [[ $(grep -c drop <<<"$FL") == 2 ]]; then
  ok "2 flujos DROP de prioridad 200 (por encima del reenvío normal, prioridad 10):"
  while read -r l; do info "   $l"; done < <(sed -E 's/^ *cookie=([^,]*),.*(hard_timeout=[0-9]+).*(priority=[^ ]*) actions=(.*)/cookie=\1 \2 \3 → \4/' <<<"$FL")
else mal "no se encontraron los flujos de cuarentena"; fi
Q=$(api /v1/quarantines | jq -c '.active[0] // empty')
corte

paso "El portal deja de responder desde Lab-Cliente"
c=$(portal 3); T_FALLO=$(now)
[[ $c != 200 ]] && ok "portal inaccesible desde Lab-Cliente (código ${c:-000}, tiempo agotado)" || mal "el portal seguía respondiendo (HTTP $c)"

paso "La administración sigue disponible"
h=$(vm $K hostname 2>/dev/null)
[[ $h == lab-cliente ]] && ok "SSH de administración a Lab-Cliente operativo (red 192.168.150.0/24, fuera de la SDN)" || mal "sin acceso SSH a Lab-Cliente"
vm $K 'ping -c1 -W1 192.168.150.10 >/dev/null' && ok "Lab-Cliente alcanza a Lab-Centinela por la red de gestión" || mal "gestión sin conectividad"
c=$(vm $C "curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://10.10.0.10/api/health")
[[ $c == 200 ]] && ok "el portal sigue sirviendo al resto de la red (Centinela → Víctima: HTTP $c)" || mal "Víctima no responde a Centinela (HTTP $c)"
corte

volcar
paso "Cuenta regresiva de la cuarentena"
EXPIRA=$(jq -r .expires_utc <<<"${Q:-{\}}")
VENCIDA_EN_PAUSA=0
[[ "$(api /v1/quarantines | jq -r '.active|length')" == 0 ]] && VENCIDA_EN_PAUSA=1
while :; do
  rem=$(api /v1/quarantines | jq -r '.active[0].remaining_s // 0')
  r=${rem%.*}; ((r <= 0)) && break
  printf '\r   ⏳ Lab-Cliente aislado · quedan %s%3ss%s ' "$B" "$r" "$N"
  sleep 1
done
printf '\r   ⏳ cuarentena vencida en el controlador (%s UTC)              \n' "${EXPIRA:11:12}"
((VENCIDA_EN_PAUSA)) && info "(venció mientras la presentación estaba en pausa; las métricas no se ven afectadas)"

paso "Recuperación automática"
# Espera a que el monitor independiente registre la recuperación (no a una comprobación manual)
for i in $(seq 120); do read -r MF MO ML MN < <(monitor_resultado); [[ $MO != - ]] && break; sleep 0.5; done
[[ $MO != - ]] && ok "monitor independiente: conectividad recuperada a las $(date -d @"${MO%.*}" +%H:%M:%S) ($MN sondeos)" \
  || mal "el monitor no registró la recuperación"
T0=$(now); c=000
for i in $(seq 60); do c=$(portal 1); [[ $c == 200 ]] && break; sleep 0.5; done
T_OK=$(now)
T_OK_CLIENTE=$(vm $K 'date +%s.%N')
[[ $c == 200 ]] && ok "conectividad restaurada automáticamente sin intervención" || mal "el portal no volvió (HTTP $c)"
FIN=$(api /v1/quarantines | jq -c '.history[0]')
info "fin de la cuarentena: $(jq -r .end_reason <<<"$FIN") · flujos de prioridad 200 restantes: $(vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp' | grep -c 'priority=200')"

paso "Nuevo acceso al portal desde Lab-Cliente"
c=$(portal); [[ $c == 200 ]] && ok "portal disponible otra vez (HTTP $c)" || mal "portal no responde (HTTP $c)"
CUARENTENA_INICIADA=0

paso "Resumen de tiempos y resultados"
EV=$(jq -r .fecha_evento_utc <<<"$A"); AP=$(jq -r '.extra.applied_utc // empty' <<<"$FIN")
epoch() { date -d "$1" +%s.%N; }
END_E=$(epoch "$(jq -r .ended_utc <<<"$FIN")")
read -r MF MO ML MN < <(monitor_resultado)
fila() { printf '   %-55s %s\n' "$1" "$2"; }
echo "   ${B}Detección y respuesta${N}"
fila "Detección (paquete → alerta ingerida por el procesador):" "$(jq -r .latencia_deteccion_ms <<<"$A") ms"
fila "Procesamiento de la alerta:" "$(jq -r .tiempo_procesamiento_ms <<<"$A") ms"
fila "Aplicación OpenFlow en el controlador (con barrera):" "$(jq -r .apply_ms <<<"$FIN") ms"
fila "Detección → política aplicada:" "$(jq -r .latencia_politica_ms <<<"$A") ms"
[[ -n $AP ]] && fila "Envío del marcador → política aplicada (relojes VM):" "$(ms "$T_MARCADOR" "$(epoch "$AP")") ms"
echo "   ${B}Duración y recuperación (independientes de las pausas)${N}"
fila "Duración configurada:" "$(jq -r .duration_s <<<"$FIN") s"
[[ -n $AP ]] && fila "Duración efectiva de la política (aplicada → finalizada):" "$(ms "$(epoch "$AP")" "$END_E") ms"
if [[ $MF != - && $MO != - ]]; then
  fila "Interrupción efectiva de conectividad (monitor en Cliente):" "$(ms "$MF" "$MO") ms"
  fila "Recuperación efectiva (fin de la política → portal OK):" "$(ms "$END_E" "$MO") ms"
else fila "Interrupción/recuperación efectivas:" "no medidas (monitor sin datos)"; fi
echo "   ${B}Interacción del expositor (informativo, no es una métrica)${N}"
fila "Comprobación manual del portal (paso 14):" "$(date -d @"${T_OK_CLIENTE%.*}" +%H:%M:%S), $(ms "$END_E" "$T_OK_CLIENTE") ms después del fin"
fila "Duración total de la presentación desde el marcador:" "$(ms "$T_HOST_MARCADOR" "$T_OK") ms"
echo
printf '   %s\n' "${RESUMEN[@]}"
if ((FALLOS == 0)); then printf '\n%s   RESULTADO: demostración completada con éxito (%d comprobaciones).%s\n' "$B$G" "${#RESUMEN[@]}" "$N"
else printf '\n%s   RESULTADO: %d comprobaciones fallidas.%s\n' "$B$R" "$FALLOS" "$N"; fi
((FALLOS == 0))
