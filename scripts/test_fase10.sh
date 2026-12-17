#!/usr/bin/env bash
# Pruebas de la fase 10 (dashboard): compilación offline, capturas, interfaz real y demostración.
#   scripts/test_fase10.sh [--sin-capturas]
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase10"; mkdir -p "$EV/screenshots"
CAPT=1; [[ "${1:-}" == "--sin-capturas" ]] && CAPT=0
"$ROOT/scripts/dashboard.sh" start >/dev/null
"$ROOT/scripts/sync_clocks.sh" >/dev/null
PY="$ROOT/.venv-api/bin/python"

log "1. Compilación offline desde cero (npm ci --offline en un directorio limpio)"
T=$(mktemp -d); cp -r "$ROOT/frontend/"{package.json,package-lock.json,.npmrc,index.html,vite.config.ts,tsconfig.json,src,public} "$T/"
sed -i "s|cache=../offline/npm/cache|cache=$ROOT/offline/npm/cache|" "$T/.npmrc"
( cd "$T" && PATH="$ROOT/.tools/node/bin:$PATH" npm ci --offline --no-audit --no-fund && PATH="$ROOT/.tools/node/bin:$PATH" npm run build ) > "$EV/01_compilacion_offline.log" 2>&1
okb=$?; cdn=$(grep -rlE 'https?://(fonts\.googleapis|cdn\.|unpkg|jsdelivr)' "$T/dist" 2>/dev/null | wc -l); rm -rf "$T"
res "1 Compilación offline reproducible" "$([[ $okb == 0 && $cdn == 0 ]]; echo $?)" "npm ci --offline + tsc + vite build sin Internet; 0 referencias a CDN o fuentes remotas"

if ((CAPT)); then
  log "2. Capturas reales en 1366×768, 1600×900 y 1920×1080"
  n=0; for r in 1366x768 1600x900 1920x1080; do
    n=$((n + $(timeout 400 /usr/bin/python3.12 "$ROOT/scripts/dashboard_capturas.py" --res $r --vistas login,resumen,topologia,dispositivos,alertas,detalle,cuarentenas,metricas,historial,demo,reportes 2>&1 | grep -c captura)))
  done
  res "2 Capturas de todas las vistas" "$([[ $n == 33 ]]; echo $?)" "$n/33 capturas en evidence/phase10/screenshots/"
fi

log "3. Interfaz real: cuarentena, recarga, topología, recuperación, reconexión, exportación, roles"
timeout 600 /usr/bin/python3.12 "$ROOT/scripts/dashboard_verificar.py" > "$EV/03_interfaz.log" 2>&1
tail -1 "$EV/03_interfaz.log" | jq . > "$EV/03_interfaz.json"
while IFS=$'\t' read -r r nm d; do res "3.$nm" "$([[ $r == PASA ]]; echo $?)" "$d"; done < <(jq -r '.[] | [.resultado, .prueba, .detalle] | @tsv' "$EV/03_interfaz.json")

log "4. Demostración PASO A PASO desde el dashboard con pausas simuladas de 8 s"
asegurar_sin_cuarentena
"$PY" "$ROOT/scripts/api_cli.py" POST /demostraciones '{"escenario":"completa","paso_a_paso":true}' > /dev/null
dup=$("$PY" "$ROOT/scripts/api_cli.py" POST /demostraciones '{"escenario":"info"}' | cut -c1-3)
"$PY" - "$ROOT" <<'PY' > "$EV/04_demo_paso_a_paso.json"
import sys, time, json
sys.path.insert(0, sys.argv[1] + "/scripts")
from api_cli import sesion
c, csrf = sesion()
fin = time.time() + 400
while time.time() < fin:
    d = c.get("/demostraciones/actual").json()["demo"]
    if d["estado"] != "en_curso":
        break
    if d["esperando"]:
        time.sleep(8)                         # el «expositor» tarda 8 s en pulsar Continuar
        c.post("/demostraciones/actual/continuar", headers={"X-CSRF-Token": csrf})
    time.sleep(0.5)
print(json.dumps(d, ensure_ascii=False))
PY
f=$EV/04_demo_paso_a_paso.json
res "4 Demo paso a paso: mediciones independientes de las pausas" "$([[ $(jq -r .estado "$f") == completada && $(jq '.tiempos.recuperacion_efectiva_ms < 2000' "$f") == true && $(jq '.tiempos.interrupcion_efectiva_ms < (.tiempos.duracion_configurada_s*1000 + 3000)' "$f") == true ]]; echo $?)" \
  "$(jq -r '"completada \(.pasos|map(select(.estado=="ok"))|length)/\(.pasos|length) pasos; interrupción \(.tiempos.interrupcion_efectiva_ms) ms (configurada \(.tiempos.duracion_configurada_s) s); recuperación \(.tiempos.recuperacion_efectiva_ms) ms; con 4 pausas de 8 s"' "$f")"
res "5 Sin demostraciones simultáneas" "$([[ $dup == 409 ]]; echo $?)" "un segundo escenario durante la demo → HTTP $dup"

log "6. Sin Internet"
res "6 Funciona sin Internet" "$([[ $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "panel servido desde Lab-Centinela; fuentes, iconos y gráficas locales"
asegurar_sin_cuarentena
resumen "Resumen pruebas fase 10 (dashboard)"
