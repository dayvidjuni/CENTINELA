#!/usr/bin/env python3
"""Agente ligero de CENTINELA para Lab-Victima y Lab-Cliente (solo biblioteca estándar).

Escucha en la IP de ADMINISTRACIÓN (puerto 9110) y solo atiende a Lab-Centinela
(nftables + token). Funciones:

  GET  /v1/metricas          CPU, RAM, disco, carga, tiempo activo, contadores de interfaces y
                             estado de servicios (datos reales de /proc y systemd)
  POST /v1/demo/marcador     (solo si demo_enabled) envía UN marcador benigno predefinido al
                             portal por la red EXPERIMENTAL: {"tipo": info|advertencia|cuarentena|normal}
  GET  /v1/demo/portal       (solo si demo_enabled) comprueba el portal desde este equipo

No ejecuta órdenes arbitrarias: los destinos y peticiones son fijos en el código.
"""
from __future__ import annotations

import hmac
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONF = "/etc/centinela/agent.json"
PORTAL = "http://10.10.0.10"
TIPOS = {"info", "advertencia", "cuarentena"}
NORMAL_PATHS = ("/", "/static/css/portal.css", "/static/js/app.js", "/api/health")


def load_conf() -> dict:
    with open(CONF, encoding="utf-8") as fh:
        c = json.load(fh)
    with open(c["token_file"], encoding="utf-8") as fh:
        c["token"] = fh.read().strip()
    return c


class Sampler(threading.Thread):
    """Muestrea /proc/stat cada 2 s para calcular el uso real de CPU."""

    def __init__(self):
        super().__init__(daemon=True)
        self.cpu_pct = None
        self._prev = None

    @staticmethod
    def _read():
        with open("/proc/stat") as fh:
            v = [int(x) for x in fh.readline().split()[1:]]
        idle = v[3] + v[4]
        return sum(v), idle

    def run(self):
        while True:
            cur = self._read()
            if self._prev:
                dt, di = cur[0] - self._prev[0], cur[1] - self._prev[1]
                if dt > 0:
                    self.cpu_pct = round(100.0 * (dt - di) / dt, 1)
            self._prev = cur
            time.sleep(2)


SAMPLER = Sampler()


def meminfo() -> dict:
    d = {}
    with open("/proc/meminfo") as fh:
        for line in fh:
            k, v = line.split(":", 1)
            d[k] = int(v.split()[0]) * 1024
    used = d["MemTotal"] - d["MemAvailable"]
    return {"total_bytes": d["MemTotal"], "usada_bytes": used, "pct": round(100 * used / d["MemTotal"], 1)}


def interfaces(names: list[str]) -> dict:
    out = {}
    for n in names:
        base = f"/sys/class/net/{n}/statistics/"
        try:
            out[n] = {k: int(open(base + k).read()) for k in
                      ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets")}
            with open(f"/sys/class/net/{n}/operstate") as fh:
                out[n]["estado"] = fh.read().strip()
        except OSError:
            out[n] = None
    return out


def services(names: list[str]) -> dict:
    out = {}
    for s in names:
        r = subprocess.run(["systemctl", "is-active", s], capture_output=True, text=True, timeout=3)
        out[s] = r.stdout.strip() or "desconocido"
    return out


def metricas(conf: dict) -> dict:
    with open("/proc/uptime") as fh:
        up = float(fh.read().split()[0])
    du = shutil.disk_usage("/")
    return {"equipo": socket.gethostname(), "rol": conf["rol"], "ts": time.time(),
            "uptime_s": int(up), "cpu_pct": SAMPLER.cpu_pct, "nucleos": os.cpu_count(),
            "carga": list(os.getloadavg()), "memoria": meminfo(),
            "disco": {"total_bytes": du.total, "usado_bytes": du.used},
            "interfaces": interfaces(conf["interfaces"]), "servicios": services(conf["servicios"])}


def curl(url: str, headers: tuple[str, ...] = (), timeout: float = 3.0, connect: float | None = None) -> dict:
    """Petición HTTP fija con curl (mismo cliente que en las demostraciones por terminal)."""
    cmd = ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code} %{time_total}",
           "--max-time", str(timeout), "-H", "Cache-Control: no-cache"]
    if connect:
        cmd += ["--connect-timeout", str(connect)]
    for h in headers:
        cmd += ["-H", h]
    t0 = time.time()
    r = subprocess.run(cmd + [url], capture_output=True, text=True, timeout=timeout + 2)
    code, _, tt = r.stdout.partition(" ")
    return {"codigo": int(code or 0), "tiempo_ms": round(float(tt or 0) * 1000, 1), "enviado_ts": t0}


class Handler(BaseHTTPRequestHandler):
    server_version = "centinela-agent"
    sys_version = ""

    def log_message(self, fmt, *args):  # registro mínimo, sin cabeceras
        print(f"{self.client_address[0]} {self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}", flush=True)

    def _send(self, code: int, body: dict):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _auth(self) -> bool:
        conf = self.server.conf
        if self.client_address[0] not in conf["clientes_permitidos"]:
            self._send(403, {"error": "origen no permitido"})
            return False
        if not hmac.compare_digest(self.headers.get("X-Centinela-Agent", "").encode(), conf["token"].encode()):
            self._send(401, {"error": "token inválido"})
            return False
        return True

    def do_GET(self):
        if not self._auth():
            return
        conf = self.server.conf
        path = self.path.split("?")[0]
        if path == "/v1/metricas":
            return self._send(200, metricas(conf))
        if path == "/v1/demo/portal" and conf.get("demo_enabled"):
            # Sondeo rápido (0,3 s conexión / 0,5 s total): resolución suficiente para medir la recuperación
            return self._send(200, curl(f"{PORTAL}/api/health?agente={int(time.time() * 1000)}", timeout=0.5, connect=0.3))
        self._send(404, {"error": "ruta no encontrada"})

    def do_POST(self):
        if not self._auth():
            return
        conf = self.server.conf
        if self.path != "/v1/demo/marcador" or not conf.get("demo_enabled"):
            return self._send(404, {"error": "ruta no encontrada"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 256)) or b"{}")
            tipo = body.get("tipo")
        except (ValueError, AttributeError):
            return self._send(400, {"error": "JSON inválido"})
        if tipo in TIPOS:
            r = curl(f"{PORTAL}/centinela-demo/{tipo}?agente={int(time.time() * 1000)}",
                     (f"X-Centinela-Demo: {tipo}",))
            return self._send(200, {"tipo": tipo, **r})
        if tipo == "normal":
            res = [{"ruta": p, **curl(PORTAL + p)} for p in NORMAL_PATHS]
            return self._send(200, {"tipo": "normal", "peticiones": res})
        self._send(400, {"error": "tipo no permitido"})


def main():
    conf = load_conf()
    SAMPLER.start()
    srv = ThreadingHTTPServer((conf["escucha"], conf["puerto"]), Handler)
    srv.conf = conf
    print(f"agente CENTINELA ({conf['rol']}) en {conf['escucha']}:{conf['puerto']}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
