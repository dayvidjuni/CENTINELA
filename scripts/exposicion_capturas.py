#!/usr/bin/env python3
"""Capturas de una demostración REAL en el modo exposición (cuarentena, recuperación, resultados).

Lanza la demostración «completa» desde el botón del modo exposición (como haría el expositor) y
captura: etapa de detección/respuesta, cuarentena (exposición y topología), recuperación y la
pantalla de resultados medidos. Requiere el túnel del dashboard (./centinela.sh iniciar).

  /usr/bin/python3.12 scripts/exposicion_capturas.py --res 1920x1080 [--salida evidence/visual_final]
"""
import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard_capturas import Marionette, ROOT, URL, PORT  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", default="1920x1080")
    ap.add_argument("--salida", default=str(ROOT / "evidence" / "visual_final"))
    a = ap.parse_args()
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    w, h = (int(x) for x in a.res.split("x"))
    pre = f"demo_{w}x{h}_"
    pw = (ROOT / "infrastructure" / "secrets" / "dashboard_admin.password").read_text().strip()
    prof = tempfile.mkdtemp(prefix="ffcent-")
    Path(prof, "user.js").write_text(f'user_pref("marionette.port", {PORT});\nuser_pref("layout.css.devPixelsPerPx", "1.0");\n')
    ff = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote", "--profile", prof],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        m = Marionette(PORT)
        m.cmd("WebDriver:NewSession", {"capabilities": {}})
        m.cmd("WebDriver:SetWindowRect", {"width": w, "height": h})
        iw, ih = m.js("return [window.innerWidth, window.innerHeight]")
        m.cmd("WebDriver:SetWindowRect", {"width": w + (w - iw), "height": h + (h - ih)})
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.js("localStorage.setItem('centinela.vista', 'isometrica')")
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.wait("return !!document.querySelector('.acceso form, .app')")
        if m.js("return !!document.querySelector('.acceso')"):
            m.js("""const s = (sel, v) => { const el = document.querySelector(sel);
                      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
                      el.dispatchEvent(new Event('input', {bubbles: true})); };
                    s('input[autocomplete=username]', arguments[0]); s('input[type=password]', arguments[1]);""", "admin", pw)
            m.js("document.querySelector('.acceso form button').click()")
            m.wait("return !!document.querySelector('.app')")
        m.cmd("WebDriver:Navigate", {"url": URL + "#/exposicion"})
        m.wait("return !!document.querySelector('.expo .iso-svg .iso-obj')")
        time.sleep(2)
        # cerrar resultados previos si los hubiera y lanzar la demostración real
        m.js("const b=[...document.querySelectorAll('.expo-resultados button')].find(x=>/Cerrar/.test(x.textContent)); b&&b.click()")
        m.js("[...document.querySelectorAll('.expo button')].find(x=>/Demostración/.test(x.textContent)).click()")
        print("demostración lanzada")
        m.wait("return !!document.querySelector('.expo-etapa.actual')", 40)
        m.shot(out / f"{pre}01_expo_en_curso.png")
        m.wait("return !!document.querySelector('.expo .iso-cuenta')", 40)
        time.sleep(3)
        m.shot(out / f"{pre}02_expo_cuarentena.png")
        m.cmd("WebDriver:Navigate", {"url": URL + "#/topologia"})
        m.wait("return !!document.querySelector('.iso-svg .iso-cuenta')", 15)
        time.sleep(1.5)
        m.shot(out / f"{pre}03_topologia_cuarentena.png")
        m.wait("return [...document.querySelectorAll('.iso-svg text')].some(t=>/Conectividad restaurada/.test(t.textContent))", 60)
        time.sleep(0.8)
        m.shot(out / f"{pre}04_topologia_recuperacion.png")
        m.cmd("WebDriver:Navigate", {"url": URL + "#/exposicion"})
        m.wait("return !!document.querySelector('.expo-resultados')", 60)
        time.sleep(1.5)
        m.shot(out / f"{pre}05_resultados.png")
        m.js("[...document.querySelectorAll('.expo-resultados button')].find(x=>/Cerrar/.test(x.textContent)).click()")
        time.sleep(1.5)
        m.shot(out / f"{pre}06_expo_final.png")
        m.cmd("WebDriver:DeleteSession")
    finally:
        ff.terminate()
        try:
            ff.wait(10)
        except subprocess.TimeoutExpired:
            ff.kill()


if __name__ == "__main__":
    main()
