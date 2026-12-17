#!/usr/bin/env bash
# Fase 12 — validación de la automatización de ./centinela.sh con evidencias.
# Apagado ordenado → arranque en frío → dashboard y portal (HTTP + render en Firefox sin ventana) →
# demostración real → recuperación automática → verificación sin Internet. Deja el laboratorio ENCENDIDO.
#   bash scripts/validar_automatizacion.sh
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/evidence/phase12/automatizacion"; mkdir -p "$OUT"
export LC_ALL=C.UTF-8 LC_NUMERIC=C
V="virsh -c qemu:///system"
R="$OUT/resumen.txt"; : > "$R"
ok=0; ko=0
res() { if [[ "$2" == 0 ]]; then ok=$((ok+1)); printf 'PASA  | %s | %s\n' "$1" "$3" | tee -a "$R"; else ko=$((ko+1)); printf 'FALLA | %s | %s\n' "$1" "$3" | tee -a "$R"; fi; }
t() { date +%s.%N; }
dt() { awk -v a="$1" -v b="$2" 'BEGIN{printf "%.1f", b-a}'; }

echo "# Validación de automatización (centinela.sh) — $(date -Iseconds)" | tee -a "$R"

# 1. Apagado ordenado
a=$(t); "$ROOT/centinela.sh" detener > "$OUT/01_detener.log" 2>&1; rc=$?; b=$(t)
apag=$($V list --all | awk '/Lab-/{print $2"="$3" "$4}' | tr '\n' ' ')
n_off=$($V list --all | grep -cE 'Lab-.*(apagado|shut off)')
res "1 Apagado ordenado (Cliente → Víctima → Centinela, sin forzar)" $([[ $rc == 0 && $n_off == 3 ]]; echo $?) "$(dt $a $b) s · $apag"
grep -q "destroy" "$OUT/01_detener.log" && res "1b Sin apagado forzado" 1 "se usó destroy" || res "1b Sin apagado forzado" 0 "solo virsh shutdown (ACPI)"

# 2. Arranque en frío
a=$(t); "$ROOT/centinela.sh" iniciar > "$OUT/02_iniciar.log" 2>&1; rc=$?; b=$(t)
fallos=$(grep -c "✘" "$OUT/02_iniciar.log")
res "2 Arranque desde las VMs apagadas" $([[ $rc == 0 && $fallos == 0 ]]; echo $?) "$(dt $a $b) s · $(grep -c '✔' "$OUT/02_iniciar.log") comprobaciones ✔, $fallos ✘ (log 02_iniciar.log)"

# 3. Idempotencia: segunda ejecución sobre el laboratorio ya encendido
a=$(t); "$ROOT/centinela.sh" iniciar > "$OUT/03_iniciar_repetido.log" 2>&1; rc=$?; b=$(t)
res "3 iniciar es idempotente (segunda ejecución)" $([[ $rc == 0 ]] && ! grep -q "✘" "$OUT/03_iniciar_repetido.log"; echo $?) "$(dt $a $b) s sin cambios ni errores"
"$ROOT/centinela.sh" estado > "$OUT/04_estado.log" 2>&1

# 4. Dashboard y portal (los mismos accesos que abre «./centinela.sh abrir»)
d=$(curl -s -o /dev/null -w '%{http_code}' -m 5 http://127.0.0.1:8090/)
s=$(curl -s -m 5 http://127.0.0.1:8090/api/salud)
res "4 Dashboard accesible (túnel de gestión)" $([[ $d == 200 && $s == *ok* ]]; echo $?) "http://127.0.0.1:8090/ → HTTP $d · salud $s"
p=$(curl -s -o /dev/null -w '%{http_code}' -m 5 http://127.0.0.1:8088/)
ph=$(curl -s -m 5 http://127.0.0.1:8088/api/health)
res "5 Portal académico accesible (vía Lab-Cliente, red experimental)" $([[ $p == 200 ]]; echo $?) "http://127.0.0.1:8088/ → HTTP $p · $ph"
/usr/bin/python3.12 "$ROOT/scripts/dashboard_capturas.py" --res 1366x768 --vistas resumen,exposicion \
  --salida "$OUT" --prefijo tras_arranque_ > "$OUT/05_render.log" 2>&1
n=$(grep -c captura "$OUT/05_render.log"); res "6 Dashboard renderizado en el navegador (Firefox sin ventana)" $([[ $n -ge 2 ]]; echo $?) "$n capturas en evidence/phase12/automatizacion/"

# 5. Demostración real con recuperación automática (terminal)
a=$(t); "$ROOT/centinela.sh" demo > "$OUT/06_demo.log" 2>&1; rc=$?; b=$(t)
res "7 Demostración completa (./centinela.sh demo)" $([[ $rc == 0 ]] && grep -q "completada con éxito" "$OUT/06_demo.log"; echo $?) \
  "$(dt $a $b) s · $(grep -o 'completada con éxito ([0-9]* comprobaciones)' "$OUT/06_demo.log")"
grep -q "conectividad restaurada automáticamente" "$OUT/06_demo.log"; r1=$?
act=$("$ROOT/scripts/cuarentena.sh" estado 2>/dev/null | grep -o 'Activas: [0-9]*')
pc=$(ssh -F "$ROOT/infrastructure/ssh_config" lab-cliente "curl -s -o /dev/null -m 3 -w '%{http_code}' http://10.10.0.10/")
res "8 Recuperación automática sin intervención" $([[ $r1 == 0 && "$act" == "Activas: 0" && $pc == 200 ]]; echo $?) "$act · portal desde Lab-Cliente HTTP $pc"

# 6. Sin Internet
"$ROOT/scripts/check_offline.sh" > "$OUT/07_check_offline.log" 2>&1
lin=$(grep -E "^Resumen" "$OUT/07_check_offline.log")
modo=$("$ROOT/scripts/lab_network_mode.sh" status 2>&1 | tail -1)
res "9 Funcionamiento sin Internet" $([[ "$lin" == *" 0 fallos"* ]]; echo $?) "$lin · red de gestión: $modo"

echo "Total: $ok pasan, $ko fallan" | tee -a "$R"
[[ $ko == 0 ]]
