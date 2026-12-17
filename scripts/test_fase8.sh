#!/usr/bin/env bash
# Pruebas de la fase 8 (motor de políticas y cuarentena) sobre la red REAL.
#   scripts/test_fase8.sh [--reboot]   (--reboot: reinicia Lab-Centinela DURANTE una cuarentena)
# Las pruebas se ejecutan en serie; al terminar el laboratorio queda sin cuarentenas y con la
# duración configurada original.
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase8"; mkdir -p "$EV"
REBOOT=0; [[ "${1:-}" == "--reboot" ]] && REBOOT=1
DUR_ORIG=$(vm $C "grep -oP '^quarantine_duration_s: \K[0-9]+' /etc/centinela/alerts.yaml")
trap '"$ROOT/scripts/cuarentena.sh" duracion "$DUR_ORIG" >/dev/null; asegurar_sin_cuarentena' EXIT
"$ROOT/scripts/sync_clocks.sh" >/dev/null
asegurar_sin_cuarentena
q_by_alert() { api /v1/quarantines | jq -c --arg a "$1" '[.active[], .history[]] | map(select(.alert_id==$a))[0] // empty'; }
marcar() {  # duración → JSON de la alerta de cuarentena resultante
  "$ROOT/scripts/cuarentena.sh" duracion "$1" >/dev/null; sleep 2
  local d; d=$(vm_now); "$ROOT/scripts/generar_evento.sh" cuarentena >/dev/null; esperar_alerta 9100003 "$d"
}
iso2epoch() { date -d "$1" +%s.%N; }

log "1. Pruebas unitarias del controlador (cuarentena, identidad, duraciones, persistencia)"
PYTHONWARNINGS=ignore "$ROOT/.venv-controller/bin/python" -m pytest "$ROOT/controller/tests" -q 2>&1 | tail -2 | save 01_unitarias_controlador.txt
res "1 Pruebas unitarias del controlador" "$(grep -q '26 passed' "$EV/01_unitarias_controlador.txt"; echo $?)" "$(tail -1 "$EV/01_unitarias_controlador.txt")"

log "2-5. Cuarentena temporal, precedencia OpenFlow, administración y expiración automática"
A=$(marcar 15); sleep 0.5
QA=$(q_by_alert "$(jq -r .id <<<"$A")")
{ echo "# $(date -Is)"; echo "## alerta"; jq -c '{id, sid, ip_origen, mac_origen, estado, accion, resultado, latencia_politica_ms}' <<<"$A"
  echo "## cuarentena"; jq . <<<"$QA"
  echo "## flujos (prioridad 200 > 10 de reenvío)"; vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp'
  echo "## portal desde Lab-Cliente: $(portal_code 3)"
  echo "## administración: ssh Lab-Cliente → $(vm $K hostname) ; ping gestión Cliente→Centinela: $(vm $K 'ping -c1 -W1 192.168.150.10 >/dev/null && echo OK || echo FALLA')"
  echo "## anfitrión → Lab-Cliente (SSH gestión): $(vm $K 'echo OK')"
  echo "## Centinela → Víctima (servicio protegido sigue disponible): HTTP $(vm $C "curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://10.10.0.10/api/health")"; } | save 02_cuarentena_temporal.txt
f=$EV/02_cuarentena_temporal.txt
res "2 Cuarentena aplicada por la alerta autorizada" "$([[ $(jq -r .estado <<<"$A") == mitigada && $(jq -r .target <<<"$QA") == lab-cliente ]]; echo $?)" "alerta → mitigada; lab-cliente aislado $(jq -r .duration_s <<<"$QA")s en $(jq -r .apply_ms <<<"$QA") ms"
res "3 Precedencia sobre el reenvío ordinario" "$([[ $(grep -c 'priority=200.*actions=drop' "$f") == 2 ]] && grep -q '## portal desde Lab-Cliente: 000' "$f"; echo $?)" "2 flujos DROP prioridad 200; portal inaccesible desde Cliente"
res "4 Administración y servicios protegidos intactos" "$(grep -q 'ssh Lab-Cliente → lab-cliente' "$f" && grep -q 'Centinela: OK' "$f" && grep -q 'HTTP 200' "$f"; echo $?)" "SSH/gestión operativos; Víctima sigue sirviendo"
esperar 25 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; q_active) == 0 ]]"
t_end=$(api /v1/quarantines | jq -r '.history[0].ended_utc')
esperar 20 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; portal_code 1) == 200 ]]"; t_ok=$(vm $K 'date +%s.%N')
rec=$(awk -v a="$(iso2epoch "$t_end")" -v b="$t_ok" 'BEGIN{printf "%.0f", (b-a)*1000}')
{ echo "fin=$(api /v1/quarantines | jq -c '.history[0] | {end_reason, ended_utc}')"; echo "flujos prioridad 200 restantes: $(flows200)"; echo "recuperación efectiva: $rec ms"; } | save 05_expiracion.txt
res "5 Expiración y restauración automáticas" "$([[ $(flows200) == 0 && $(api /v1/quarantines | jq -r '.history[0].end_reason') == expirada ]]; echo $?)" "flujos retirados por el switch; portal accesible $rec ms después del fin"

log "6. Evento repetido: no prolonga la cuarentena"
# Un cliente ya aislado no puede volver a enviar el marcador (su TCP no llega a Víctima). El caso
# real de repetición son varias peticiones con marcador ANTES de que el aislamiento surta efecto:
# se envían dos seguidas por la misma conexión keep-alive (≈1 ms entre ambas).
"$ROOT/scripts/cuarentena.sh" duracion 60 >/dev/null; sleep 2
d=$(vm_now)
vm $K "curl -s -o /dev/null -o /dev/null --max-time 3 -H 'X-Centinela-Demo: cuarentena' \
  'http://10.10.0.10/centinela-demo/cuarentena?n=1' 'http://10.10.0.10/centinela-demo/cuarentena?n=2'"
sleep 3
R=$(db "SELECT estado, resultado, cuarentena_id FROM alertas WHERE sid=9100003 AND fecha_ingesta_utc>='$d' ORDER BY fecha_ingesta_utc")
exp1=$(api /v1/quarantines | jq -r '.active[0].expires_utc'); sleep 2
exp2=$(api /v1/quarantines | jq -r '.active[0].expires_utc')
{ echo "## alertas del marcador repetido"; jq -c '.[]' <<<"$R"; echo "cuarentenas activas: $(q_active)"
  echo "vencimiento: $exp1 → $exp2"; api /v1/quarantines | jq -c '.counters'; } | save 06_evento_repetido.txt
res "6 Evento repetido sin prolongar" "$([[ $(jq length <<<"$R") == 2 && $(jq -r '.[0].estado' <<<"$R") == mitigada && $(jq -r '.[1].estado' <<<"$R") == agrupada && $(q_active) == 1 && $exp1 == "$exp2" ]]; echo $?)" "2 alertas → 1 cuarentena (mitigada + agrupada); vencimiento sin cambios"

log "7. Restauración manual autorizada"
t0=$(date +%s.%N); out=$("$ROOT/scripts/cuarentena.sh" restaurar)
esperar 10 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; portal_code 1) == 200 ]]"; t1=$(date +%s.%N)
{ echo "$out"; api /v1/quarantines | jq -c '.history[0] | {id, end_reason, ended_utc}'; echo "portal de nuevo accesible en $(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.0f", (b-a)*1000}') ms"
  vm $C "sudo grep -h 'MANUALMENTE' /var/log/centinela/controller-events.jsonl | tail -1" | jq -r .message; } | save 07_restauracion_manual.txt
res "7 Restauración manual autorizada y auditada" "$([[ $(api /v1/quarantines | jq -r '.history[0].end_reason') == manual && $(flows200) == 0 ]] && grep -q 'admin:' "$EV/07_restauracion_manual.txt"; echo $?)" "$(sed -n 3p "$EV/07_restauracion_manual.txt"); queda registrada con el usuario"

log "8. Protección: equipos que nunca se aíslan, token, duraciones e identidad"
{ for t in lab-victima lab-centinela 10.10.0.10 10.10.0.1 192.168.150.30 192.168.150.1 192.168.150.10 anfitrion; do
    printf '%-16s → %s\n' "$t" "$(api_post /v1/quarantines "{\"target\":\"$t\",\"duration_s\":15}" | tr '\n' ' ')"; done
  printf '%-16s → %s\n' "token falso" "$(vm $C "curl -s -w ' %{http_code}' -X POST -H 'X-Centinela-Token: falso' -d '{\"target\":\"lab-cliente\"}' http://127.0.0.1:8080/v1/quarantines")"
  for dsec in 45 600 0; do printf '%-16s → %s\n' "duración $dsec" "$(api_post /v1/quarantines "{\"target\":\"lab-cliente\",\"duration_s\":$dsec}" | tr '\n' ' ')"; done
  printf '%-16s → %s\n' "MAC suplantada" "$(api_post /v1/quarantines '{"target":"lab-cliente","duration_s":15,"observed_mac":"52:54:00:aa:bb:cc"}' | tr '\n' ' ')"
  echo "## marcador de cuarentena enviado DESDE Lab-Victima (no aislable)"
  d=$(vm_now); vm $V "curl -s -o /dev/null --max-time 3 -H 'X-Centinela-Demo: cuarentena' http://10.10.0.1/centinela-demo/cuarentena"
  esperar_alerta 9100003 "$d" | jq -c '{ip_origen, estado, resultado}'
  echo "## cuarentenas activas: $(q_active)"; } | save 08_proteccion.txt
f=$EV/08_proteccion.txt
n403=$(grep -cE '^(lab-victima|lab-centinela|10\.10\.0\.1 |10\.10\.0\.10|192\.168|anfitrion).* 403' "$f")
res "8 Nunca se aíslan Víctima, Centinela, anfitrión ni la gestión" "$([[ $n403 == 8 ]]; echo $?)" "8/8 objetivos protegidos rechazados con 403"
res "9 Token, duración máxima e identidad" "$(grep -q 'token falso .* 401' "$f" && [[ $(grep -cE '^duración .* 400' "$f") == 3 ]] && grep -q 'MAC suplantada .* 422' "$f" && grep -q '"estado":"rechazada"' "$f" && grep -q 'activas: 0' "$f"; echo $?)" "token falso 401; 45/600/0 s → 400; MAC suplantada 422; marcador desde Víctima rechazado"

log "10. Reinicio del controlador durante una cuarentena"
A=$(marcar 60); sleep 1
vm $C 'sudo systemctl restart centinela-controller'
esperar 30 bash -c "source '$ROOT/scripts/lib_test.sh'; [[ \$(vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller') == true ]]"; sleep 2
{ echo "## tras reiniciar el controlador"; api /v1/quarantines | jq -c '.active[0] | {id, target, remaining_s}'
  echo "flujos prioridad 200: $(flows200)"; echo "portal desde Cliente: $(portal_code 3)"
  vm $C "sudo grep -h quarantine_recovered /var/log/centinela/controller-events.jsonl | tail -1" | jq -r .message; } | save 10_reinicio_controlador.txt
f=$EV/10_reinicio_controlador.txt
res "10 Cuarentena sobrevive al reinicio del controlador" "$([[ $(flows200) == 2 ]] && grep -q 'portal desde Cliente: 000' "$f" && grep -q 'recuperada tras reinicio' "$f"; echo $?)" "estado recuperado de disco; flujos (cookie propia) intactos; cliente sigue aislado"
"$ROOT/scripts/cuarentena.sh" restaurar >/dev/null; asegurar_sin_cuarentena

log "11. Reconciliación política ↔ switch"
A=$(marcar 60); sleep 12
vm $C 'sudo ovs-ofctl -O OpenFlow13 del-flows br-exp "cookie=0xce4711/-1"'
n0=$(flows200)
esperar 25 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; flows200) == 2 ]]"
n1=$(flows200)
"$ROOT/scripts/cuarentena.sh" restaurar >/dev/null; sleep 12
vm $C 'sudo ovs-ofctl -O OpenFlow13 add-flow br-exp "cookie=0xce4711,priority=200,in_port=2,actions=drop"'
o0=$(flows200); p0=$(portal_code 2)
esperar 25 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; flows200) == 0 ]]"
o1=$(flows200); p1=$(portal_code 3)
{ echo "Flujos de cuarentena borrados a mano: $n0 → reinstalados por el controlador: $n1"
  echo "Flujo huérfano añadido a mano (sin cuarentena activa): $o0 (portal $p0) → tras reconciliar: $o1 (portal $p1)"
  vm $C "sudo grep -h quarantine_reconciled /var/log/centinela/controller-events.jsonl | tail -2" | jq -r .message; } | save 11_reconciliacion.txt
res "11 Reconciliación con el estado del switch" "$([[ $n0 == 0 && $n1 == 2 && $o0 == 1 && $o1 == 0 && $p1 == 200 ]]; echo $?)" "flujos ausentes reinstalados; flujo huérfano eliminado; conectividad restablecida"
asegurar_sin_cuarentena

log "12. Fallo del procesador de alertas durante la cuarentena"
A=$(marcar 15); vm $C 'sudo systemctl stop centinela-alerts'
st=$(vm $C 'systemctl is-active centinela-alerts')
esperar 30 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; portal_code 1) == 200 ]]"; pc=$(portal_code 3)
vm $C 'sudo systemctl start centinela-alerts'
echo "procesador: $st durante la cuarentena · portal tras expirar: $pc · flujos 200: $(flows200)" | save 12_fallo_procesador.txt
res "12 Recuperación aunque falle el procesador" "$([[ $st != active && $pc == 200 && $(flows200) == 0 ]]; echo $?)" "procesador detenido; la cuarentena expiró en el switch y el portal volvió"

log "13. Controlador caído al vencer la cuarentena"
A=$(marcar 15); vm $C 'sudo systemctl stop centinela-controller'
sleep 18
fl=$(flows200)
vm $C 'sudo systemctl start centinela-controller'
esperar 30 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; portal_code 1) == 200 ]]"
{ echo "flujos prioridad 200 con el controlador detenido tras el vencimiento: $fl (los retiró el switch por hard_timeout)"
  echo "portal tras volver el controlador: $(portal_code 3)"
  vm $C "sudo grep -h 'mientras el controlador estaba detenido' /var/log/centinela/controller-events.jsonl | tail -1" | jq -r .message
  api /v1/quarantines | jq -c '.history[0] | {id, end_reason}'; } | save 13_controlador_caido.txt
res "13 Expiración con el controlador caído" "$([[ $fl == 0 ]] && grep -q 'expirada_durante_reinicio' "$EV/13_controlador_caido.txt" && grep -q 'portal tras volver el controlador: 200' "$EV/13_controlador_caido.txt"; echo $?)" "el switch retiró la cuarentena solo; al volver, el controlador la registra como expirada"

log "14. Demostración interrumpida: el cliente no queda aislado"
"$ROOT/scripts/demo_seguridad.sh" --duracion 120 --sin-tunel >"$EV/14_demo_interrumpida.log" 2>&1 &
pid=$!
esperar 120 bash -c "[[ \$(source '$ROOT/scripts/lib_test.sh'; q_active) == 1 ]]"; sleep 1
kill -TERM $pid; wait $pid 2>/dev/null
sleep 2
{ echo "cuarentenas activas tras interrumpir: $(q_active)"; echo "portal: $(portal_code 3)"
  api /v1/quarantines | jq -c '.history[0] | {end_reason, duration_s}'; tail -3 "$EV/14_demo_interrumpida.log" | sed 's/\x1b\[[0-9;]*m//g'; } | save 14_demo_interrumpida.txt
res "14 Interrupción de la demo restaura al cliente" "$([[ $(q_active) == 0 && $(portal_code 3) == 200 && $(api /v1/quarantines | jq -r '.history[0].end_reason') == manual ]]; echo $?)" "SIGTERM en plena cuarentena de 120 s → restauración manual inmediata"

if ((REBOOT)); then
  log "15. Reinicio de Lab-Centinela durante una cuarentena"
  n_db=$(vm $C "sudo sqlite3 /var/lib/centinela/alerts/centinela-seguridad.db 'SELECT COUNT(*) FROM alertas'")
  A=$(marcar 120); sleep 1
  vm $C 'sudo systemctl reboot' || true; sleep 10; vm_wait $C 240
  esperar 60 bash -c "source '$ROOT/scripts/lib_test.sh'; [[ \$(vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller' 2>/dev/null) == true ]]"; sleep 3
  "$ROOT/scripts/sync_clocks.sh" >/dev/null
  { echo "## tras el reinicio"; vm $C 'for s in centinela-ovs centinela-controller centinela-suricata centinela-alerts; do echo "$s: $(systemctl is-active $s)"; done'
    echo "alertas en la BD antes=$n_db después=$(vm $C "sudo sqlite3 /var/lib/centinela/alerts/centinela-seguridad.db 'SELECT COUNT(*) FROM alertas'")"
    api /v1/quarantines | jq -c '.active[0] | {id, remaining_s}'; echo "flujos prioridad 200: $(flows200)"; echo "portal: $(portal_code 3)"; } | save 15_reinicio_centinela.txt
  f=$EV/15_reinicio_centinela.txt
  "$ROOT/scripts/cuarentena.sh" restaurar >/dev/null; asegurar_sin_cuarentena
  res "15 Recuperación tras reiniciar Lab-Centinela" "$([[ $(grep -c ': active$' "$f") == 4 && $(grep -oP 'antes=\K[0-9]+' "$f") -le $(grep -oP 'después=\K[0-9]+' "$f") ]] && grep -q 'flujos prioridad 200: 2' "$f" && grep -q 'portal: 000' "$f"; echo $?)" "servicios activos, alertas persistentes, cuarentena reinstalada con su tiempo restante"
else RES+=("OMITIDA | 15 Reinicio de Lab-Centinela durante una cuarentena | ejecutar con --reboot"); fi

log "16. Sin Internet"
res "16 Funciona sin Internet" "$([[ $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "red de gestión aislada, sin NAT"
resumen "Resumen pruebas fase 8 (políticas y cuarentena)"
