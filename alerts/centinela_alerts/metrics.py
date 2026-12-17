"""Métricas para la futura API/panel. Solo valores MEDIDOS; lo no disponible se marca como tal."""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

NO_DISP = "no_disponible"


def _summary(values: list[float]) -> dict | str:
    v = [x for x in values if x is not None]
    if not v:
        return NO_DISP
    v.sort()
    return {"n": len(v), "media": round(statistics.fmean(v), 2), "mediana": round(statistics.median(v), 2),
            "min": round(v[0], 2), "max": round(v[-1], 2)}


def _processes() -> dict:
    if psutil is None:
        return NO_DISP
    wanted = {"suricata": ("Suricata-Main", "suricata"), "controlador": ("osken-manager",),
              "procesador_alertas": ("centinela_alerts",)}
    out = {}
    for p in psutil.process_iter(["name", "cmdline", "memory_info", "cpu_times", "create_time"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
            for key, names in wanted.items():
                if p.info["name"] in names or any(n in cmd for n in names if len(n) > 12):
                    cpu = sum(p.info["cpu_times"][:2]) if p.info["cpu_times"] else 0
                    age = max(1.0, time.time() - p.info["create_time"])
                    out[key] = {"pid": p.pid, "rss_mb": round(p.info["memory_info"].rss / 2**20, 1),
                                "cpu_medio_pct": round(100 * cpu / age, 2)}
        except (psutil.Error, TypeError):
            continue
    for k in wanted:
        out.setdefault(k, NO_DISP)
    vm = psutil.virtual_memory()
    out["sistema"] = {"cpu_pct": psutil.cpu_percent(interval=None), "ram_usada_mb": round(vm.used / 2**20),
                      "ram_total_mb": round(vm.total / 2**20), "carga_1m": round(psutil.getloadavg()[0], 2)}
    return out


def build_status(proc) -> dict:
    st = proc.store
    cfg = proc.cfg
    total = st.scalar("SELECT COUNT(*) FROM alertas")
    sensor_ts, sensor = st.sensor_stats()
    sensor_out = NO_DISP
    if sensor:
        cap, dec = sensor.get("capture", {}), sensor.get("decoder", {})
        sensor_out = {"fecha_utc": sensor_ts, "uptime_s": sensor.get("uptime"),
                      "paquetes_capturados": cap.get("kernel_packets"),
                      "paquetes_descartados_kernel": cap.get("kernel_drops"),
                      "paquetes_decodificados": dec.get("pkts"), "bytes_decodificados": dec.get("bytes"),
                      "alertas_motor": sensor.get("detect", {}).get("alert"),
                      "flujos_tcp": sensor.get("tcp", {}).get("sessions")}
    hc, h = proc.client.health()
    qc, q = proc.client.quarantines()
    quarantine = NO_DISP
    apply_ms = []
    if qc == 200:
        hist = q.get("history", [])
        apply_ms = [x.get("apply_ms") for x in hist + q.get("active", [])]
        quarantine = {"activas": len(q.get("active", [])), "finalizadas": len(hist),
                      "contadores": q.get("counters"), "activa_detalle": q.get("active")}
    observed = set(st.column_values("SELECT DISTINCT ip_origen FROM alertas")) | \
        set(st.column_values("SELECT DISTINCT ip_destino FROM alertas"))
    return {
        "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "zona_presentacion": cfg.display_timezone,
        "procesador": {"uptime_s": int(time.monotonic() - proc.started), **proc.stats,
                       "lector": {"fichero": cfg.eve_file, "inodo": proc.tailer.inode,
                                  "desplazamiento": proc.tailer.offset, **proc.tailer.stats},
                       "duracion_cuarentena_s": cfg.quarantine_duration_s},
        "eventos": {"total": total, "por_severidad": st.counts("severidad"),
                    "por_categoria": st.counts("categoria"), "por_politica": st.counts("politica"),
                    "por_estado": st.counts("estado"),
                    "marcados_revision": st.scalar("SELECT COUNT(*) FROM alertas WHERE revision=1")},
        "equipos": {"inventario": sorted(cfg.inventory), "ips_observadas_en_alertas": sorted(observed)},
        "cuarentenas": quarantine,
        "tiempos_ms": {
            "evento_a_ingesta": _summary(st.column_values("SELECT latencia_deteccion_ms FROM alertas")),
            "evento_a_politica_aplicada": _summary(st.column_values(
                "SELECT latencia_politica_ms FROM alertas WHERE latencia_politica_ms IS NOT NULL")),
            "procesamiento_por_alerta": _summary(st.column_values("SELECT tiempo_procesamiento_ms FROM alertas")),
            "aplicacion_openflow_controlador": _summary(apply_ms),
            "recuperacion_efectiva": "se mide en scripts/demo_seguridad.sh (sondeo real desde Lab-Cliente)",
        },
        "sensor_suricata": sensor_out,
        "controlador": h if hc == 200 else NO_DISP,
        "recursos": _processes(),
    }
