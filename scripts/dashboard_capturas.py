#!/usr/bin/env python3
"""Capturas REALES del dashboard de CENTINELA con Firefox sin ventana (Marionette, sin descargas).

Requiere el túnel activo (scripts/dashboard.sh start). Inicia sesión con las credenciales de
infrastructure/secrets/ y captura las vistas indicadas en evidence/phase10/screenshots/.

  /usr/bin/python3.12 scripts/dashboard_capturas.py [--res 1600x900] [--vistas resumen,alertas] [--prefijo x]
"""
import argparse
import base64
import json
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "phase10" / "screenshots"
URL = "http://127.0.0.1:8090/"
PORT = 2830


class Marionette:
    def __init__(self, port):
        for _ in range(80):
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=60)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Marionette no responde")
        self.buf, self.n = b"", 0
        self._read()

    def _read(self):
        while b":" not in self.buf:
            self.buf += self.s.recv(65536)
        n, _, rest = self.buf.partition(b":")
        n = int(n)
        while len(rest) < n:
            rest += self.s.recv(1 << 20)
        self.buf = rest[n:]
        return json.loads(rest[:n])

    def cmd(self, name, params=None):
        self.n += 1
        d = json.dumps([0, self.n, name, params or {}]).encode()
        self.s.sendall(str(len(d)).encode() + b":" + d)
        while True:
            m = self._read()
            if m[0] == 1 and m[1] == self.n:
                if m[2]:
                    raise RuntimeError(f"{name}: {m[2]}")
                return m[3]

    def js(self, script, *args):
        return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args)})["value"]

    def wait(self, cond, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(cond):
                    return True
            except RuntimeError:
                pass
            time.sleep(0.25)
        raise RuntimeError(f"Tiempo agotado: {cond}")

    def shot(self, path: Path, full=False):
        png = base64.b64decode(self.cmd("WebDriver:TakeScreenshot", {"full": full})["value"])
        path.write_bytes(png)
        print(f"captura: {path}")


VISTAS = {
    "resumen": ("#/resumen", "document.querySelectorAll('.kpi .valor').length === 4 && (document.querySelector('.topo canvas') || document.querySelector('.iso-svg .iso-obj'))"),
    "topologia": ("#/topologia", "document.querySelector('.topo canvas') || document.querySelector('.iso-svg .iso-obj')"),
    "dispositivos": ("#/dispositivos", "document.querySelectorAll('.tabla tbody tr').length >= 3"),
    "alertas": ("#/alertas", "document.querySelectorAll('.tabla tbody tr').length > 0"),
    "cuarentenas": ("#/cuarentenas", "document.querySelector('.kpis')"),
    "metricas": ("#/metricas", "document.querySelectorAll('.panel').length > 8"),
    "historial": ("#/historial", "document.querySelector('.tabla') || document.querySelector('.vacio')"),
    "exposicion": ("#/exposicion", "document.querySelector('.expo .iso-svg .iso-obj') && document.querySelectorAll('.expo-kpi strong').length === 4"),
    "detalle": (None, "document.querySelector('.cajon .linea li')"),
    "demo": ("#/demo", "document.querySelector('.escenarios')"),
    "reportes": ("#/reportes", "document.querySelectorAll('.panel').length >= 5"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", default="1600x900")
    ap.add_argument("--vistas", default=",".join(["login"] + list(VISTAS)))
    ap.add_argument("--prefijo", default="")
    ap.add_argument("--usuario", default="admin")
    ap.add_argument("--espera", type=float, default=2.5)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--vista", choices=["isometrica", "clasica"], default="isometrica")
    ap.add_argument("--salida", default=str(OUT))
    a = ap.parse_args()
    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in a.res.split("x"))
    pw = (ROOT / "infrastructure" / "secrets" / f"dashboard_{a.usuario}.password").read_text().strip()
    prof = tempfile.mkdtemp(prefix="ffcent-")
    Path(prof, "user.js").write_text(f'user_pref("marionette.port", {PORT});\nuser_pref("layout.css.devPixelsPerPx", "1.0");\n')
    ff = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote", "--profile", prof],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        m = Marionette(PORT)
        m.cmd("WebDriver:NewSession", {"capabilities": {}})
        m.cmd("WebDriver:SetWindowRect", {"width": w, "height": h})
        # Ajusta el viewport exacto (la ventana incluye bordes en modo headless)
        iw, ih = m.js("return [window.innerWidth, window.innerHeight]")
        m.cmd("WebDriver:SetWindowRect", {"width": w + (w - iw), "height": h + (h - ih)})
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.js("localStorage.setItem('centinela.vista', arguments[0])", a.vista)
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.wait("return !!document.querySelector('.acceso form, .app')")
        vistas = a.vistas.split(",")
        pre = f"{a.prefijo}{w}x{h}_"
        if "login" in vistas and m.js("return !!document.querySelector('.acceso')"):
            time.sleep(1)
            m.shot(out / f"{pre}01_login.png")
        if m.js("return !!document.querySelector('.acceso')"):
            m.js("""const s = (sel, v) => { const el = document.querySelector(sel);
                      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
                      el.dispatchEvent(new Event('input', {bubbles: true})); };
                    s('input[autocomplete=username]', arguments[0]); s('input[type=password]', arguments[1]);""", a.usuario, pw)
            m.js("document.querySelector('.acceso form button').click()")
            m.wait("return !!document.querySelector('.app')")
        for i, v in enumerate([x for x in vistas if x in VISTAS], start=2):
            ruta, cond = VISTAS[v]
            if v == "detalle":   # detalle de la alerta más reciente que aplicó una cuarentena
                aid = m.cmd("WebDriver:ExecuteAsyncScript", {"script": """const done = arguments[arguments.length - 1];
                    fetch('/api/v1/alertas?por_pagina=1&q=CUARENTENA').then(r => r.json()).then(d => done(d.items[0].id));"""})["value"]
                ruta = f"#/alertas?id={aid}"
                m.js("location.hash = '#/historial'"); time.sleep(0.5)
            m.js(f"location.hash = '{ruta}'")
            m.wait(f"return !!({cond})", 30)
            time.sleep(a.espera)
            m.shot(out / f"{pre}{i:02d}_{v}.png", full=a.full)
        m.cmd("WebDriver:DeleteSession")
    finally:
        ff.terminate()
        try:
            ff.wait(10)
        except subprocess.TimeoutExpired:
            ff.kill()


if __name__ == "__main__":
    main()
