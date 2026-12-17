#!/usr/bin/env bash
# Pruebas de la fase 6 (Suricata sobre mon0) en el laboratorio REAL.
#   scripts/test_fase6.sh [--reboot]    (--reboot: reinicia Lab-Centinela y comprueba persistencia)
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase6"; mkdir -p "$EV"
REBOOT=0; [[ "${1:-}" == "--reboot" ]] && REBOOT=1
S=/run/suricata-centinela/command.socket
EVE=/var/log/suricata/centinela/eve.json
"$ROOT/scripts/sync_clocks.sh" >/dev/null
asegurar_sin_cuarentena

log "1-2. Servicio, validación y alcance de la captura"
{ echo "# $(date -Is)"; vm $C "systemctl status centinela-suricata --no-pager | head -9
  sudo suricata -T -c /etc/suricata/centinela.yaml >/dev/null 2>&1 && echo 'validación -T: OK'
  echo '## interfaces capturadas (suricatasc iface-list)'; sudo suricatasc -c iface-list $S
  echo '## línea de órdenes'; ps -o args= -C Suricata-Main
  echo '## af-packet en la configuración'; sudo grep -A2 '^af-packet' /etc/suricata/centinela.yaml
  echo '## HOME_NET'; sudo grep 'HOME_NET:' /etc/suricata/centinela.yaml | head -1"; } | save 02_servicio_y_alcance.txt
f=$EV/02_servicio_y_alcance.txt
res "1 Servicio activo y configuración válida" "$(grep -q 'Active: active' "$f" && grep -q 'validación -T: OK' "$f"; echo $?)" "centinela-suricata activo; suricata -T OK"
ifl=$(vm $C "sudo suricatasc -c iface-list $S" | jq -c .message.ifaces)
res "2 Solo se monitoriza mon0" "$([[ $ifl == '["mon0"]' ]] && grep -q -- '--af-packet=mon0' "$f"; echo $?)" "interfaces=$ifl (ni mgmt0 ni interfaces físicas)"

log "3. Recepción real del tráfico experimental"
a=$(vm $C "sudo suricatasc -c 'iface-stat mon0' $S" | jq .message.pkts)
"$ROOT/scripts/generar_evento.sh" normal >/dev/null
sleep 1
b=$(vm $C "sudo suricatasc -c 'iface-stat mon0' $S" | jq .message.pkts)
drop=$(vm $C "sudo suricatasc -c 'iface-stat mon0' $S" | jq '.message.drop')
echo "mon0 paquetes antes=$a después=$b descartados=$drop" | save 03_recepcion_trafico.txt
res "3 Recepción de tráfico en mon0" "$([[ $((b - a)) -gt 0 && $drop == 0 ]]; echo $?)" "+$((b - a)) paquetes tras navegación de Cliente, $drop descartados"

log "4-5. eve.json y detección de los tres marcadores"
desde=$(vm_now_local)
for t in info advertencia cuarentena; do "$ROOT/scripts/generar_evento.sh" $t >/dev/null; sleep 0.3; done
sleep 2
{ echo "# $(date -Is)"; vm $C "sudo ls -l $EVE; echo '## últimas 50 líneas JSON válidas:'; sudo tail -n 50 $EVE | jq -c . >/dev/null && echo SÍ
  echo '## alertas locales generadas'; sudo jq -c 'select(.event_type==\"alert\" and .alert.signature_id>=9100001 and .alert.signature_id<=9100003 and .timestamp>=\"${desde:0:19}\") | {timestamp, sid:.alert.signature_id, msg:.alert.signature, src_ip, src_mac:.ether.src_mac, dest_ip, url:.http.url}' $EVE"; } | save 04_marcadores.txt
f=$EV/04_marcadores.txt
sids=$(grep -o '"sid":91000[0-9]*' "$f" | sort -u | tr '\n' ' ')
res "4 eve.json generado y válido" "$(grep -q '^SÍ$' "$f"; echo $?)" "registro EVE JSON presente; últimas 50 líneas parsean"
res "5 Detección de los tres marcadores" "$([[ $sids == '"sid":9100001 "sid":9100002 "sid":9100003 ' ]]; echo $?)" "SIDs detectados: $sids"
asegurar_sin_cuarentena

log "6. Navegación ordinaria (incluido login) sin alertas locales ni cuarentenas"
desde=$(vm_now_local)
{ echo "# $(date -Is)"; "$ROOT/scripts/generar_evento.sh" normal
  vm $K 'rm -f /tmp/cj6; curl -s -o /dev/null -w "login → %{http_code}\n" -c /tmp/cj6 -H "Content-Type: application/json" -H "X-Requested-With: portal" -X POST -d "{\"usuario\":\"diego.flores\",\"password\":\"Pinoalto2026\"}" http://10.10.0.10/api/login
    for p in me dashboard courses grades schedule; do curl -s -o /dev/null -w "/api/$p → %{http_code}\n" -b /tmp/cj6 http://10.10.0.10/api/$p; done
    curl -s -o /dev/null -w "logout → %{http_code}\n" -b /tmp/cj6 -H "X-Requested-With: portal" -X POST http://10.10.0.10/api/logout; rm -f /tmp/cj6'
  sleep 2; echo "## alertas locales desde $desde:"; vm $C "sudo jq -c 'select(.event_type==\"alert\" and .alert.signature_id>=9100001 and .alert.signature_id<=9100003 and .timestamp>=\"${desde:0:19}\") | .alert.signature_id' $EVE | wc -l"
  echo "## cuarentenas activas: $(q_active)"; } | save 06_navegacion_normal.txt
f=$EV/06_navegacion_normal.txt
nloc=$(sed -n '/## alertas locales/{n;p}' "$f")
res "6 Navegación cotidiana sin cuarentenas" "$([[ $nloc == 0 && $(q_active) == 0 && $(grep -cE '→ (HTTP )?(200|401)' "$f") -ge 12 ]]; echo $?)" "12 peticiones ordinarias (estáticos, login, 5 vistas, logout; 401 esperado sin sesión) → 0 alertas locales, 0 cuarentenas"

log "7. Privacidad del registro"
leak=$(vm $C "sudo grep -c -e Pinoalto2026 -e portal_session -e '\"cookie\"' -e request_body $EVE")
echo "Apariciones de contraseña, cookie de sesión o cuerpos HTTP en eve.json: $leak" | save 07_privacidad.txt
res "7 Sin contraseñas, cookies ni cuerpos en EVE" "$([[ $leak == 0 ]]; echo $?)" "0 apariciones tras un login real"

log "8. Rotación de registros"
{ echo "# $(date -Is)"; vm $C "sudo logrotate -f /etc/logrotate.d/centinela-suricata && sleep 2 && sudo ls -l /var/log/suricata/centinela/"
  desde=$(vm_now_local); "$ROOT/scripts/generar_evento.sh" info; sleep 2
  vm $C "echo '## servicio tras rotar:' \$(systemctl is-active centinela-suricata)
    echo '## alerta escrita en el NUEVO eve.json:'; sudo grep -c 9100001 $EVE"; } | save 08_rotacion.txt
f=$EV/08_rotacion.txt
res "8 Rotación con logrotate" "$(grep -q 'eve.json.1' "$f" && grep -q 'tras rotar: active' "$f" && [[ $(tail -1 "$f") -ge 1 ]]; echo $?)" "eve.json.1 creado, Suricata reabre eve.json y sigue escribiendo"

log "9-10. Salud, estadísticas y recursos"
{ echo "# $(date -Is)"; vm $C "echo uptime: \$(sudo suricatasc -c uptime $S | jq .message)s
  sudo suricatasc -c 'iface-stat mon0' $S | jq -c .message
  echo '## último evento de estadísticas'; sudo tac /var/log/suricata/centinela/eve.json.1 $EVE 2>/dev/null | grep -m1 '\"event_type\":\"stats\"' | jq -c '{timestamp, uptime:.stats.uptime, kernel_packets:.stats.capture.kernel_packets, kernel_drops:.stats.capture.kernel_drops, decoder_pkts:.stats.decoder.pkts, alerts:.stats.detect.alert}'
  echo '## recursos (systemd)'; systemctl show centinela-suricata -p MemoryCurrent -p MemoryMax -p CPUQuotaPerSecUSec -p Nice
  ps -o rss=,pcpu=,etime= -C Suricata-Main | awk '{printf \"RSS %d MB, CPU %s%%, tiempo %s\n\", \$1/1024, \$2, \$3}'"; } | save 10_salud_recursos.txt
f=$EV/10_salud_recursos.txt
mem=$(grep -oP 'MemoryCurrent=\K[0-9]+' "$f")
res "9 Salud y estadísticas del sensor" "$(grep -q '"kernel_packets"' "$f" && grep -q '^uptime: [0-9]' "$f"; echo $?)" "socket de control responde; estadísticas cada 30 s en EVE"
res "10 Control de recursos" "$([[ -n $mem && $mem -lt 1258291200 ]]; echo $?)" "memoria $((mem / 1048576)) MB (límite 1200 MB, CPUQuota 150 %, Nice 5)"

if ((REBOOT)); then
  log "11. Persistencia tras reiniciar Lab-Centinela"
  { echo "# $(date -Is)"; vm $C 'sudo systemctl reboot' || true; sleep 10; vm_wait $C 240 && echo "SSH disponible"
    esperar 120 bash -c "source '$ROOT/scripts/lib.sh'; vm $C 'sudo suricatasc -c uptime $S >/dev/null 2>&1'"
    vm $C 'uptime; for s in centinela-ovs centinela-controller centinela-suricata centinela-alerts; do echo "$s: $(systemctl is-active $s)"; done'
    "$ROOT/scripts/sync_clocks.sh" >/dev/null; desde=$(vm_now_local)
    "$ROOT/scripts/generar_evento.sh" info; sleep 2
    vm $C "sudo jq -c 'select(.event_type==\"alert\" and .timestamp>=\"${desde:0:19}\") | .alert.signature_id' $EVE"; } | save 11_persistencia_reinicio.txt
  f=$EV/11_persistencia_reinicio.txt
  res "11 Persistencia tras reinicio" "$([[ $(grep -c ': active$' "$f") == 4 ]] && grep -q '^9100001$' "$f"; echo $?)" "4 servicios activos y detección operativa tras reiniciar"
else RES+=("OMITIDA | 11 Persistencia tras reinicio | ejecutar con --reboot"); fi

log "12. Sin Internet"
ni=$(vm $C 'timeout 5 curl -sI https://rules.emergingthreats.net >/dev/null; echo $?')
res "12 Funciona sin Internet" "$([[ $ni != 0 && $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "sin salida a Internet; reglas desde copia local"
asegurar_sin_cuarentena
resumen "Resumen pruebas fase 6 (Suricata)"
