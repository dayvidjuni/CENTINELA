"""Núcleo de la API: fuentes de datos reales, recolector de métricas, bucle en vivo y monitor de
recuperación. Reutiliza los servicios existentes; NO duplica el controlador ni el procesador:

  controlador OS-Ken   → http://127.0.0.1:8080 (GET; POST de restauración con su token, nunca al navegador)
  procesador alertas   → SQLite en modo SOLO LECTURA + estado.json
  Lab-Victima/Cliente  → agentes ligeros por la red de administración (token, solo desde Centinela)
  Lab-Centinela        → psutil + systemctl locales
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx
import psutil

from .auth import Limiter, Users
from .config import Settings
from .db import AlertsDB, Database, utc_iso

log = logging.getLogger("centinela.api")
LOCAL_PORT = 4294967294
NO_DISP = None


def parse_iso(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def port_key(p) -> str:
    return "LOCAL" if str(p) in ("LOCAL", str(LOCAL_PORT)) else str(p)


class RateTracker:
    """Convierte contadores acumulados en tasas. Si un contador retrocede (reinicio del switch,
    del servicio o de la VM) se descarta esa muestra: nunca se publican tasas negativas."""

    def __init__(self):
        self.prev: dict[str, tuple[float, float]] = {}

    def rate(self, key: str, value: float | None, ts: float) -> float | None:
        if value is None:
            return None
        p = self.prev.get(key)
        self.prev[key] = (value, ts)
        if p is None or ts <= p[1] or value < p[0]:
            return None
        return (value - p[0]) / (ts - p[1])


class Core:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.db = Database(cfg.database)
        self.alerts = AlertsDB(cfg.alerts_db)
        self.users = Users(cfg.users_file)
        self.limiter = Limiter(cfg.login_max_failures, cfg.login_window_seconds)
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.5))
        self.rates = RateTracker()
        self.started = time.time()
        self.ws_clients: set = set()
        self.snapshot: dict = {"listo": False}
        self.live: dict = {}
        self.devices_state: dict = {}
        self.port_rates: dict = {}
        self.quarantines: dict = {}
        self.watchers: dict[str, asyncio.Task] = {}
        self.demo = None                      # DemoRunner (demo.py)
        self._tasks: list[asyncio.Task] = []
        self._last_alert_mark = None
        self.collect_errors = 0
        psutil.cpu_percent(None)

    # ================================================================ fuentes
    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()

    async def ctl(self, path: str) -> dict | None:
        try:
            r = await self.http.get(self.cfg.controller_api + path)
            return r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    async def ctl_post(self, path: str, body: dict) -> tuple[int, dict]:
        try:
            r = await self.http.post(self.cfg.controller_api + path, json=body,
                                     headers={"X-Centinela-Token": self._read(self.cfg.controller_token_file)})
            return r.status_code, r.json()
        except (httpx.HTTPError, ValueError, OSError) as exc:
            return 0, {"error": f"controlador no disponible ({exc.__class__.__name__})"}

    async def agent(self, dev: dict, path: str, method: str = "GET", body: dict | None = None,
                    timeout: float = 3.0) -> tuple[int, dict | None]:
        if not dev.get("agente"):
            return 0, None
        try:
            r = await self.http.request(method, dev["agente"] + path, json=body, timeout=timeout,
                                        headers={"X-Centinela-Agent": self._read(self.cfg.agent_token_file)})
            return r.status_code, r.json()
        except (httpx.HTTPError, ValueError, OSError):
            return 0, None

    async def services_local(self) -> dict:
        proc = await asyncio.create_subprocess_exec("systemctl", "is-active", *self.cfg.local_services,
                                                    stdout=asyncio.subprocess.PIPE)
        out, _ = await proc.communicate()
        return dict(zip(self.cfg.local_services, out.decode().split()))

    def alerts_status(self) -> dict | None:
        try:
            with open(self.cfg.alerts_status, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def local_metrics(self) -> dict:
        nic = psutil.net_io_counters(pernic=True)
        vm = psutil.virtual_memory()
        du = psutil.disk_usage("/")
        ifs = {}
        for n in ("mgmt0", "br-exp", "expv0", "expc0", "mon0"):
            c = nic.get(n)
            if c:
                ifs[n] = {"rx_bytes": c.bytes_recv, "tx_bytes": c.bytes_sent,
                          "rx_packets": c.packets_recv, "tx_packets": c.packets_sent, "estado": "up"}
        return {"equipo": "lab-centinela", "ts": time.time(), "uptime_s": int(time.time() - psutil.boot_time()),
                "cpu_pct": psutil.cpu_percent(None), "nucleos": psutil.cpu_count(),
                "carga": list(psutil.getloadavg()),
                "memoria": {"total_bytes": vm.total, "usada_bytes": vm.total - vm.available,
                            "pct": round(100 * (vm.total - vm.available) / vm.total, 1)},
                "disco": {"total_bytes": du.total, "usado_bytes": du.used}, "interfaces": ifs}

    # ============================================================== recolector
    async def collect_once(self) -> None:
        now = time.time()
        rows: list[tuple] = []
        ts = int(now)

        def put(serie, valor):
            if valor is not None:
                rows.append((ts, serie, round(float(valor), 3)))

        # ---- puertos del switch (contadores OpenFlow reales del controlador)
        ports = await self.ctl("/v1/ports")
        pr = {}
        if ports:
            for plist in ports.get("ports", {}).values():
                for p in plist:
                    k = port_key(p["port"])
                    r = {f: self.rates.rate(f"p{k}.{f}", p[c], now) for f, c in
                         (("rx_pps", "rx_packets"), ("tx_pps", "tx_packets"),
                          ("rx_Bps", "rx_bytes"), ("tx_Bps", "tx_bytes"))}
                    pr[k] = {**r, "nombre": p["name"], "rx_packets": p["rx_packets"], "tx_packets": p["tx_packets"],
                             "rx_bytes": p["rx_bytes"], "tx_bytes": p["tx_bytes"], "rx_dropped": p["rx_dropped"],
                             "tx_dropped": p["tx_dropped"]}
                    for f, v in r.items():
                        put(f"p{k}.{f}", v)
        self.port_rates = pr

        # ---- equipos (agentes + métricas locales) y servicios
        states = {}
        local_svc = await self.services_local()
        for d in self.cfg.devices:
            if d.get("local"):
                m, code = self.local_metrics(), 200
                m["servicios"] = {s: local_svc.get(s, "desconocido") for s in d.get("servicios", [])}
            else:
                code, m = await self.agent(d, "/v1/metricas")
            n = d["nombre"]
            reach = code == 200 and m is not None
            put(f"h.{n}.up", 1 if reach else 0)
            entry = {"alcanzable": reach, "ts": now, "metricas": m if reach else None}
            if reach:
                put(f"h.{n}.cpu", m.get("cpu_pct"))
                put(f"h.{n}.mem", m["memoria"]["pct"])
                ifc = (m.get("interfaces") or {}).get(d.get("interfaz_exp")) or {}
                rx = self.rates.rate(f"h.{n}.exp_rx", ifc.get("rx_bytes"), now)
                tx = self.rates.rate(f"h.{n}.exp_tx", ifc.get("tx_bytes"), now)
                put(f"h.{n}.exp_rx_Bps", rx)
                put(f"h.{n}.exp_tx_Bps", tx)
                entry["exp_rx_Bps"], entry["exp_tx_Bps"] = rx, tx
                for s, st in (m.get("servicios") or {}).items():
                    put(f"s.{s}@{n}.up", 1 if st == "active" else 0)
            states[n] = entry
        self.devices_state = states

        # ---- sensor Suricata y procesador (estado.json del procesador)
        st = self.alerts_status()
        if st and isinstance(st.get("sensor_suricata"), dict):
            s = st["sensor_suricata"]
            t = parse_iso(s.get("fecha_utc"))
            if t:
                put("suricata.pps", self.rates.rate("suricata.pkts", s.get("paquetes_capturados"), t.timestamp()))
        ctl_status = await self.ctl("/v1/status")
        if ctl_status:
            c = ctl_status["controller"]["counters"]
            put("ctl.packet_in_ps", self.rates.rate("ctl.packet_in", c.get("packet_in"), now))
            put("ctl.flujos", ctl_status.get("flow_count"))
        if rows:
            await asyncio.to_thread(self.db.executemany, "INSERT INTO metricas(ts, serie, valor) VALUES (?,?,?)", rows)
        self.snapshot = {"listo": True, "ts": now, "controlador": ctl_status, "procesador": st,
                         "servicios_locales": local_svc}

    async def collect_loop(self):
        last_ret = 0.0
        while True:
            t0 = time.monotonic()
            try:
                await self.collect_once()
            except Exception:  # noqa: BLE001 — el recolector nunca debe detenerse
                self.collect_errors += 1
                log.exception("error en el recolector")
            if time.time() - last_ret > 3600:
                r = await asyncio.to_thread(self.db.retention, self.cfg.retention_hours, self.cfg.audit_retention_days)
                log.info("retención aplicada: %s", r)
                last_ret = time.time()
            await asyncio.sleep(max(0.5, self.cfg.collect_interval_s - (time.monotonic() - t0)))

    # ============================================================ bucle en vivo
    async def live_once(self) -> dict:
        q = await self.ctl("/v1/quarantines")
        if q is not None:
            self.quarantines = q
            for a in q.get("active", []):
                if a["remaining_s"] <= 6 and a["id"] not in self.watchers:
                    self.watch_recovery(a["id"], a["target"])
        try:
            mark = await asyncio.to_thread(self.alerts.one,
                                           "SELECT COUNT(*) AS n, MAX(fecha_ingesta_utc) AS ultima FROM alertas")
        except Exception:  # noqa: BLE001
            mark = None
        self.live = {"tipo": "vivo", "hora_servidor": utc_iso(), "cuarentenas": q,
                     "alertas": mark, "demo": self.demo.public() if self.demo else None}
        return self.live

    async def live_loop(self):
        while True:
            try:
                msg = await self.live_once()
                await self.broadcast(msg)
            except Exception:  # noqa: BLE001
                log.exception("error en el bucle en vivo")
            await asyncio.sleep(self.cfg.live_interval_s)

    async def broadcast(self, msg: dict):
        dead = []
        data = json.dumps(msg, ensure_ascii=False, default=str)
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(data)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    # ================================================== monitor de recuperación
    def watch_recovery(self, qid: str, target: str):
        """Mide la recuperación REAL independientemente del navegador y de cualquier pausa: sondea el
        portal desde el equipo aislado (agente, red experimental) hasta que vuelve a responder."""
        self.watchers[qid] = asyncio.create_task(self._watch(qid, target))

    async def _watch(self, qid: str, target: str):
        dev = self.cfg.device(target)
        ended = None
        deadline = time.time() + 180
        while time.time() < deadline:
            if ended is None:
                q = await self.ctl("/v1/quarantines")
                if q:
                    h = next((x for x in q.get("history", []) if x["id"] == qid), None)
                    if h and h.get("ended_utc"):
                        ended = h
                await asyncio.sleep(0.4)
                continue
            t0 = time.time()
            code, r = await self.agent(dev, "/v1/demo/portal", timeout=3)
            t1 = time.time()
            if code == 200 and r and r.get("codigo") == 200:
                fin = parse_iso(ended["ended_utc"]).timestamp()
                ms = round(((t0 + t1) / 2 - fin) * 1000, 1)
                self.db.execute("INSERT OR REPLACE INTO recuperaciones VALUES (?,?,?,?,?,?,?)",
                                (qid, target, ended["ended_utc"], utc_iso((t0 + t1) / 2), max(ms, 0.0),
                                 ended.get("end_reason"), "sondeo del portal desde el equipo aislado (agente)"))
                await self.broadcast({"tipo": "recuperacion", "cuarentena_id": qid, "objetivo": target,
                                      "recuperacion_ms": max(ms, 0.0)})
                break
            await asyncio.sleep(0.1)
        self.watchers.pop(qid, None)

    # ================================================================= estado
    def quarantined_targets(self) -> dict:
        return {a["target"]: a for a in (self.quarantines or {}).get("active", [])}

    def device_status(self, d: dict) -> str:
        st = self.devices_state.get(d["nombre"])
        if st is None:
            return "desconocido"
        if d["nombre"] in self.quarantined_targets():
            return "cuarentena"
        return "disponible" if st["alcanzable"] else "sin_conexion"

    def start(self):
        self._tasks = [asyncio.create_task(self.collect_loop()), asyncio.create_task(self.live_loop())]

    async def stop(self):
        for t in self._tasks + list(self.watchers.values()):
            t.cancel()
        await self.http.aclose()


def since_iso(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(timespec="milliseconds")
