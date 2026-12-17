#!/usr/bin/env bash
# Pruebas de la fase 7 (procesador de alertas) — unitarias (anfitrión y VM) + integración real.
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase7"; mkdir -p "$EV"
DBF=/var/lib/centinela/alerts/centinela-seguridad.db
"$ROOT/scripts/sync_clocks.sh" >/dev/null
asegurar_sin_cuarentena

log "1. Pruebas unitarias (JSON válido/incompleto, duplicados, rotación, reinicio, políticas)"
{ echo "## anfitrión"; PYTHONWARNINGS=ignore "$ROOT/.venv-controller/bin/python" -m pytest "$ROOT/alerts/tests" -q 2>&1 | tail -2
  echo "## dentro de Lab-Centinela (mismo Python 3.12 de producción)"
  vm_push $C /tmp/alerts-tests alerts/centinela_alerts alerts/tests alerts/config
  vm $C 'cd /tmp/alerts-tests/alerts && PYTHONWARNINGS=ignore /opt/centinela/venv-controller/bin/python -m pytest tests -q -p no:cacheprovider 2>&1 | tail -2; rm -rf /tmp/alerts-tests'; } | save 01_unitarias.txt
f=$EV/01_unitarias.txt
res "1 Pruebas unitarias del procesador" "$([[ $(grep -c '23 passed' "$f") == 2 ]]; echo $?)" "23/23 en el anfitrión y 23/23 en Lab-Centinela"

log "2. Servicio y separación de bases de datos"
{ vm $C "systemctl is-active centinela-alerts; systemctl is-enabled centinela-alerts; sudo ls -l $DBF; sudo sqlite3 $DBF '.tables'"
  echo "## Lab-Victima (BD académica, MySQL) no contiene datos de seguridad:"; vm $V "sudo mysql -N -e 'SHOW DATABASES' | grep -c centinela || true"; } | save 02_servicio_bd.txt
f=$EV/02_servicio_bd.txt
res "2 Servicio activo y BD separada" "$(grep -qx active "$f" && grep -qx enabled "$f" && grep -q alertas "$f" && [[ $(tail -1 "$f") == 0 ]]; echo $?)" "SQLite propia en Lab-Centinela; la BD académica sigue en MySQL de Lab-Victima"

log "3. Procesamiento y normalización de una alerta real"
desde=$(vm_now); "$ROOT/scripts/generar_evento.sh" info >/dev/null
A=$(esperar_alerta 9100001 "$desde")
echo "$A" | jq . | save 03_alerta_normalizada.txt
campos=$(jq -r '[.id, .fecha_evento_utc, .ip_origen, .ip_destino, .protocolo, .sid, .descripcion, .categoria, .severidad, .estado, .accion, .resultado, .tiempo_procesamiento_ms, .latencia_deteccion_ms] | map(select(. != null and . != "")) | length' <<<"$A")
res "3 Alerta normalizada con todos los campos" "$([[ $campos == 14 && $(jq -r .fecha_evento_utc <<<"$A") == *+00:00 ]]; echo $?)" "14/14 campos (id, UTC, IPs, protocolo, SID, categoría, severidad, estado, acción, resultado, tiempos)"
res "4 Clasificación de severidad y política" "$([[ $(jq -r '.severidad+"/"+.politica+"/"+.estado' <<<"$A") == baja/informativa/registrada ]]; echo $?)" "SID 9100001 → baja/informativa/registrada"
desde=$(vm_now); "$ROOT/scripts/generar_evento.sh" advertencia >/dev/null
W=$(esperar_alerta 9100002 "$desde")
res "5 Advertencia marcada para revisión" "$([[ $(jq -r '.severidad+"/"+.estado+"/"+(.revision|tostring)' <<<"$W") == media/en_revision/1 ]]; echo $?)" "SID 9100002 → media/en_revision, revisión=1"

log "6. Reinicio del procesador: reanuda sin duplicar"
n1=$(vm $C "sudo sqlite3 $DBF 'SELECT COUNT(*) FROM alertas'")
off1=$(vm $C "sudo sqlite3 $DBF 'SELECT desplazamiento FROM lector'")
vm $C 'sudo systemctl restart centinela-alerts'; sleep 3
n2=$(vm $C "sudo sqlite3 $DBF 'SELECT COUNT(*) FROM alertas'")
desde=$(vm_now); "$ROOT/scripts/generar_evento.sh" info >/dev/null; esperar_alerta 9100001 "$desde" >/dev/null
n3=$(vm $C "sudo sqlite3 $DBF 'SELECT COUNT(*) FROM alertas'")
{ echo "alertas antes del reinicio=$n1, tras reiniciar=$n2, tras un evento nuevo=$n3"; echo "desplazamiento guardado antes del reinicio: $off1"
  vm $C 'sudo journalctl -u centinela-alerts -n 3 --no-pager -o cat'; } | save 06_reinicio_procesador.txt
res "6 Reinicio del procesador sin duplicados" "$([[ $n1 == $n2 && $n3 == $((n2 + 1)) ]]; echo $?)" "$n1 → $n2 tras reiniciar (sin reprocesar) → $n3 con un evento nuevo"

log "7. Eventos duplicados reales (misma línea EVE leída de nuevo)"
dup1=$(vm $C "sudo cat /var/lib/centinela/alerts/estado.json" | jq .procesador.duplicadas)
vm $C "sudo sqlite3 $DBF \"UPDATE lector SET desplazamiento = MAX(0, desplazamiento - 4000)\" && sudo systemctl restart centinela-alerts"
sleep 7
n4=$(vm $C "sudo sqlite3 $DBF 'SELECT COUNT(*) FROM alertas'")
dup2=$(vm $C "sudo cat /var/lib/centinela/alerts/estado.json" | jq .procesador.duplicadas)
echo "Se retrocedió el lector 4000 bytes (relectura forzada). Alertas: $n3 → $n4. Duplicadas detectadas tras reiniciar: $dup2" | save 07_duplicados.txt
res "7 Prevención de duplicados" "$([[ $n4 == $n3 && $dup2 -ge 1 ]]; echo $?)" "relectura forzada: $dup2 duplicadas descartadas, 0 registros nuevos"

log "8. Rotación real de eve.json"
vm $C 'sudo logrotate -f /etc/logrotate.d/centinela-suricata'; sleep 2
desde=$(vm_now); "$ROOT/scripts/generar_evento.sh" info >/dev/null
R=$(esperar_alerta 9100001 "$desde"); sleep 6
rot=$(vm $C "sudo cat /var/lib/centinela/alerts/estado.json" | jq .procesador.lector.rotaciones)
echo "Alerta tras rotar: $(jq -c '{id, estado, fecha_evento_utc}' <<<"$R") · rotaciones detectadas: $rot" | save 08_rotacion.txt
res "8 Rotación del registro" "$([[ -n $R && $rot -ge 1 ]]; echo $?)" "el procesador sigue al nuevo eve.json (rotaciones=$rot) y procesa la alerta siguiente"

log "9. Métricas y estado para la futura API"
vm $C 'sudo cat /var/lib/centinela/alerts/estado.json' | save 09_estado_metricas.json
f=$EV/09_estado_metricas.json
age=$(( $(date +%s) - $(date -d "$(jq -r .generado_utc "$f")" +%s) ))
res "9 Métricas medidas y no disponibles diferenciadas" "$([[ $age -lt 30 && $(jq '.eventos.total' "$f") -gt 0 && $(jq -r '.tiempos_ms.recuperacion_efectiva' "$f") == se\ mide* ]]; echo $?)" "estado.json actualizado hace ${age}s; total=$(jq .eventos.total "$f"); valores no medibles marcados explícitamente"

log "10. Presentación en hora de Perú (almacenamiento UTC)"
{ cli recientes 3; echo "## almacenado:"; db "SELECT fecha_evento_utc FROM alertas ORDER BY fecha_evento_utc DESC LIMIT 1"; } | save 10_hora_peru.txt
f=$EV/10_hora_peru.txt
hl=$(sed -n 2p "$f" | awk '{print $2}'); hu=$(grep -oE 'T[0-9]{2}:[0-9]{2}' "$f" | head -1 | cut -c2-6)
res "10 UTC almacenado, hora de Perú mostrada" "$([[ ${hl:0:2} == $(printf '%02d' $(( (10#${hu:0:2} + 19) % 24 ))) ]]; echo $?)" "UTC $hu → Perú $hl (UTC−5)"

log "11. Sin Internet"
res "11 Funciona sin Internet" "$([[ $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "red de gestión aislada; todo local"
resumen "Resumen pruebas fase 7 (procesador de alertas)"
