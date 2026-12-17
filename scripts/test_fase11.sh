#!/usr/bin/env bash
# Pruebas de la fase 11 (métricas, histórico, retención y rendimiento) sobre datos REALES.
set -uo pipefail
source "$(dirname "$0")/lib_test.sh"
EV="$ROOT/evidence/phase11"; mkdir -p "$EV"
"$ROOT/scripts/dashboard.sh" start >/dev/null
PY="$ROOT/.venv-api/bin/python"

log "1. Reinicio de contadores: se reinicia Suricata (contadores de captura a cero)"
vm $C 'sudo systemctl restart centinela-suricata'
for _ in $(seq 60); do vm $C 'sudo suricatasc -c uptime /run/suricata-centinela/command.socket >/dev/null 2>&1' && break; sleep 2; done
"$ROOT/scripts/generar_evento.sh" normal >/dev/null; sleep 75      # dos ciclos de estadísticas (30 s) tras el reinicio

"$PY" - "$ROOT" > "$EV/01_metricas.json" <<'PY'
import sys, json, time, statistics
sys.path.insert(0, sys.argv[1] + "/scripts")
from api_cli import sesion
c, _ = sesion()
out = {}
for r in ("5m", "15m", "1h", "24h"):
    t0 = time.perf_counter(); m = c.get(f"/metricas?rango={r}"); out[f"rango_{r}"] = {"http": m.status_code, "ms": round((time.perf_counter()-t0)*1000, 1)}
m = c.get("/metricas?rango=15m").json()
s = m["series"]["series"]
out["series_con_datos"] = sorted(k for k, v in s.items() if len(v) >= 2)
out["paso_s"] = m["series"]["paso_s"]
rep = c.get("/reportes/metricas?formato=json&rango=24h").json()["datos"]
tasas = [x for x in rep if x["serie"].endswith(("_pps", "_Bps"))]
out["tasas_registradas_24h"] = len(tasas)
out["tasas_negativas"] = [x for x in tasas if x["valor"] < 0]
out["suricata_pps_ultimos"] = s.get("suricata.pps", [])[-6:]
out["cpu_ram"] = {k: v[-1][1] for k, v in s.items() if k.endswith((".cpu", ".mem")) and v}
out["disponibilidad"] = m["disponibilidad"]
h1 = c.get("/metricas?rango=1h").json()
out["alertas_1h_por_severidad"] = h1["alertas_por_severidad"]
desde = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 3600))
out["alertas_1h_api_alertas"] = c.get(f"/alertas?desde={desde}Z&por_pagina=1").json()["total"]
out["tiempos_respuesta_1h"] = [x["v"] for x in h1["tiempos_respuesta_ms"]]
out["tiempos_recuperacion_1h"] = [x["v"] for x in h1["tiempos_recuperacion_ms"]]
q = c.get("/cuarentenas").json()["history"]
out["cuarentenas_sin_medicion"] = sum(1 for x in q if not x.get("recuperacion"))
out["cuarentenas_con_medicion"] = sum(1 for x in q if x.get("recuperacion"))
lat = {}
for p in ("/estado", "/topologia", "/dispositivos", "/alertas?por_pagina=25", "/cuarentenas"):
    v = []
    for _ in range(15):
        t0 = time.perf_counter(); c.get(p); v.append((time.perf_counter()-t0)*1000)
    v.sort(); lat[p] = {"mediana_ms": round(statistics.median(v), 1), "p95_ms": round(v[13], 1)}
out["latencia_api"] = lat
print(json.dumps(out, ensure_ascii=False, indent=1))
PY
f=$EV/01_metricas.json
res "1 Intervalos 5 min, 15 min, 1 h y 24 h" "$([[ $(jq '[.rango_5m.http,.rango_15m.http,.rango_1h.http,.rango_24h.http] | all(. == 200)' "$f") == true ]]; echo $?)" "$(jq -r '"respuestas en \(.rango_5m.ms) / \(.rango_15m.ms) / \(.rango_1h.ms) / \(.rango_24h.ms) ms"' "$f")"
res "2 Series reales registradas" "$([[ $(jq '.series_con_datos | length' "$f") -ge 15 ]]; echo $?)" "$(jq '.series_con_datos|length' "$f") series con datos (puertos, CPU/RAM/tráfico de 3 VMs, Suricata, packet-in)"
res "3 Sin tasas negativas (también tras reiniciar contadores)" "$([[ $(jq '.tasas_negativas|length' "$f") == 0 && $(jq '.suricata_pps_ultimos|length' "$f") -ge 1 ]]; echo $?)" "$(jq '.tasas_registradas_24h' "$f") tasas en 24 h, 0 negativas; la serie de Suricata continúa tras su reinicio"
res "4 CPU y RAM de las tres VMs" "$([[ $(jq '.cpu_ram | length' "$f") == 6 ]]; echo $?)" "$(jq -c .cpu_ram "$f")"
res "5 Disponibilidad de servicios" "$([[ $(jq '[.disponibilidad[] | select(.pct < 0 or .pct > 100)] | length' "$f") == 0 && $(jq '.disponibilidad|length' "$f") -ge 10 ]]; echo $?)" "$(jq '.disponibilidad|length' "$f") servicios/equipos con % de disponibilidad medido"
res "6 Alertas por severidad coherentes" "$([[ $(jq '([.alertas_1h_por_severidad[]] | add // 0) == .alertas_1h_api_alertas' "$f") == true ]]; echo $?)" "$(jq -c .alertas_1h_por_severidad "$f") = $(jq .alertas_1h_api_alertas "$f") alertas en /alertas"
res "7 Tiempos de respuesta y recuperación medidos" "$([[ $(jq '.tiempos_respuesta_1h|length' "$f") -ge 1 && $(jq '.tiempos_recuperacion_1h|length' "$f") -ge 1 ]]; echo $?)" "$(jq -r '"respuesta n=\(.tiempos_respuesta_1h|length), recuperación n=\(.tiempos_recuperacion_1h|length) (\(.tiempos_recuperacion_1h|map(floor)|tostring) ms)"' "$f")"
res "8 Medido vs. no disponible diferenciados" "$([[ $(jq .cuarentenas_sin_medicion "$f") -ge 1 && $(jq .cuarentenas_con_medicion "$f") -ge 1 ]]; echo $?)" "$(jq .cuarentenas_con_medicion "$f") cuarentenas con recuperación medida; $(jq .cuarentenas_sin_medicion "$f") anteriores al monitor se muestran «no medida» (sin inventar)"

log "9. Retención y tamaño del histórico"
{ vm $C "sudo sqlite3 /var/lib/centinela/api/centinela-api.db \"SELECT COUNT(*), MIN(ts), MAX(ts) FROM metricas; SELECT COUNT(*) FROM recuperaciones; SELECT COUNT(*) FROM demostraciones;\"; sudo du -h /var/lib/centinela/api/centinela-api.db"; } | save 09_retencion.txt
min=$(sed -n 1p "$EV/09_retencion.txt" | cut -d'|' -f2)
res "9 Retención (48 h) aplicada" "$([[ $min -ge $(( $(date +%s) - 48*3600 - 3600 )) ]]; echo $?)" "$(sed -n 1p "$EV/09_retencion.txt" | cut -d'|' -f1) muestras; la más antigua dentro de 48 h; tamaño $(tail -1 "$EV/09_retencion.txt" | cut -f1)"

log "10. Rendimiento de la API y consumo"
vm $C 'ps -o rss=,pcpu= -C uvicorn; systemctl show centinela-api -p MemoryCurrent --value' | save 10_recursos_api.txt
rss=$(awk 'NR==1{print int($1/1024)}' "$EV/10_recursos_api.txt")
p95=$(jq '[.latencia_api[].p95_ms] | max' "$f")
res "10 Rendimiento de la API" "$(awk -v p=$p95 'BEGIN{exit !(p < 500)}'; echo $?)" "p95 máximo $p95 ms (vía túnel SSH); API $rss MB de RAM; $(jq -c '.latencia_api | map_values(.mediana_ms)' "$f")"
res "11 Sin Internet" "$([[ $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "métricas calculadas en el laboratorio"
resumen "Resumen pruebas fase 11 (métricas)"
