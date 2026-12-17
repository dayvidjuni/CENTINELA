#!/usr/bin/env python3
"""Capturas reales del Portal Académico con Firefox sin ventana (protocolo Marionette).

No instala nada: usa el Firefox del anfitrión y un perfil temporal. Requiere el túnel activo
(scripts/portal_tunnel.sh start). Inicia sesión con un usuario de demostración y captura
cada vista en evidence/phase5/capturas/.

  /usr/bin/python3.12 scripts/portal_capturas.py [url] [usuario] [contraseña]
"""
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8088/"
USER = sys.argv[2] if len(sys.argv) > 2 else "ana.quispe"
PASSWORD = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("PORTAL_DEMO_PASSWORD", "Pinoalto2026")
OUT = Path(__file__).resolve().parents[1] / "evidence" / "phase5" / "capturas"
PORT = 2829


class Marionette:
    def __init__(self, port):
        for _ in range(60):
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=30)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Marionette no responde")
        self.buf = b""
        self.msg_id = 0
        self._read()  # saludo inicial

    def _read(self):
        while b":" not in self.buf:
            self.buf += self.s.recv(65536)
        n, _, rest = self.buf.partition(b":")
        n = int(n)
        while len(rest) < n:
            rest += self.s.recv(65536)
        self.buf = rest[n:]
        return json.loads(rest[:n])

    def cmd(self, name, params=None):
        self.msg_id += 1
        data = json.dumps([0, self.msg_id, name, params or {}]).encode()
        self.s.sendall(str(len(data)).encode() + b":" + data)
        while True:
            msg = self._read()
            if msg[0] == 1 and msg[1] == self.msg_id:
                if msg[2]:
                    raise RuntimeError(f"{name}: {msg[2]}")
                return msg[3]

    def js(self, script, *args):
        return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args)})["value"]

    def wait(self, script, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(script):
                return True
            time.sleep(0.2)
        raise RuntimeError(f"Tiempo agotado esperando: {script}")

    def shot(self, name):
        png = base64.b64decode(self.cmd("WebDriver:TakeScreenshot", {"full": True})["value"])
        (OUT / name).write_bytes(png)
        print(f"captura: {OUT / name}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prof = tempfile.mkdtemp(prefix="ffprof-")
    Path(prof, "user.js").write_text(f'user_pref("marionette.port", {PORT});\n')
    ff = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote", "--profile", prof],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        m = Marionette(PORT)
        m.cmd("WebDriver:NewSession", {"capabilities": {}})
        m.cmd("WebDriver:SetWindowRect", {"width": 1366, "height": 900})
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.wait("return document.querySelector('[data-estado-servicio].ok') !== null")
        m.shot("01_login.png")
        m.js("""document.querySelector('#usuario').value = arguments[0];
                document.querySelector('#password').value = arguments[1];
                document.querySelector('#form-login').requestSubmit();""", USER, PASSWORD)
        m.wait("return !document.querySelector('#vista-app').hidden && document.querySelector('.kpi .valor') !== null")
        m.shot("02_inicio.png")
        for i, (ruta, sel) in enumerate([("cursos", ".curso"), ("calificaciones", ".curso-notas"),
                                         ("horario", ".bloque"), ("perfil", ".perfil dl")], start=3):
            m.js(f"location.hash = '#/{ruta}'")
            m.wait(f"return document.querySelector('{sel}') !== null")
            m.shot(f"0{i}_{ruta}.png")
        m.cmd("WebDriver:SetWindowRect", {"width": 420, "height": 860})
        m.js("location.hash = '#/inicio'")
        m.wait("return document.querySelector('.kpi .valor') !== null")
        m.shot("07_movil_inicio.png")
        m.js("document.querySelector('#btn-logout').click()")
        m.wait("return !document.querySelector('#vista-login').hidden")
        m.shot("08_sesion_cerrada.png")
        m.cmd("WebDriver:DeleteSession")
    finally:
        ff.terminate()
        try:
            ff.wait(10)
        except subprocess.TimeoutExpired:
            ff.kill()


if __name__ == "__main__":
    main()
