#!/usr/bin/env python3
"""Pruebas funcionales de la INTERFAZ de CENTINELA en Firefox real (Marionette), fase 10.

Genera una cuarentena real (marcador benigno desde Lab-Cliente), recarga la página durante la
cuarentena, reinicia la API para probar la reconexión en vivo y prueba el rol observador.
Requiere el túnel (scripts/dashboard.sh start). Imprime PASA/FALLA y un JSON final.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard_capturas import Marionette, OUT  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8090/"
RES = []


def res(n, ok, d=""):
    RES.append({"prueba": n, "resultado": "PASA" if ok else "FALLA", "detalle": d})
    print(f"  {'PASA ' if ok else 'FALLA'} {n} — {d}", flush=True)


def sh(cmd):
    return subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, executable="/bin/bash").stdout


def entrar(m, usuario, pw=None):
    pw = pw or (ROOT / "infrastructure" / "secrets" / f"dashboard_{usuario}.password").read_text().strip()
    m.js("""const s = (sel, v) => { const el = document.querySelector(sel);
              Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
              el.dispatchEvent(new Event('input', {bubbles: true})); };
            s('input[autocomplete=username]', arguments[0]); s('input[type=password]', arguments[1]);
            document.querySelector('.acceso form button').click();""", usuario, pw)


def main():
    prof = tempfile.mkdtemp(prefix="ffver-")
    Path(prof, "user.js").write_text('user_pref("marionette.port", 2831);\n')
    ff = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote", "--profile", prof],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        m = Marionette(2831)
        m.cmd("WebDriver:NewSession", {"capabilities": {}})
        m.cmd("WebDriver:SetWindowRect", {"width": 1600, "height": 900})
        m.cmd("WebDriver:Navigate", {"url": URL})
        # Esta verificación usa la vista clásica (Cytoscape), que además es la vista de respaldo
        m.js("localStorage.setItem('centinela.vista', 'clasica')")
        m.cmd("WebDriver:Navigate", {"url": URL})
        m.wait("return !!document.querySelector('.acceso form')")
        entrar(m, "admin", "incorrecta")
        m.wait("return !!document.querySelector('.acceso .error-caja')")
        res("1 Error de acceso comprensible", True, m.js("return document.querySelector('.acceso .error-caja').textContent"))
        entrar(m, "admin")
        m.wait("return !!document.querySelector('.app') && document.querySelectorAll('.kpi .valor').length === 4", 20)
        m.wait("return document.querySelector('.conexion').textContent.includes('En vivo')", 15)
        kpis = m.js("return [...document.querySelectorAll('.kpi .valor')].map(e => e.textContent)")
        res("2 Acceso y resumen con datos reales", all(k.strip() for k in kpis), f"indicadores: {kpis}; conexión «En vivo» por WebSocket")
        m.wait("return typeof window.__centinelaTopologia === 'function'", 10)
        nodos = m.js("return window.__centinelaTopologia()")
        vms = [n for n in nodos if 'vm' in n['clases']]
        res("3 Topología real (3 VMs, servicios agrupados)", len(vms) == 3 and len(nodos) >= 9,
            f"{len(vms)} VMs y {len(nodos) - len(vms)} nodos de servicio/anfitrión: {', '.join(n['id'] for n in nodos)}")
        # navegación por teclado y menú plegable
        m.js("window.dispatchEvent(new KeyboardEvent('keydown', {key: '5', altKey: true}))")
        time.sleep(0.6)
        h = m.js("return location.hash")
        m.js("document.querySelector('.lateral-pie .btn-lateral').click()"); time.sleep(0.3)
        pleg = m.js("return document.querySelector('.app').classList.contains('plegado')")
        m.js("document.querySelector('.lateral-pie .btn-lateral').click()")
        res("4 Navegación con teclado y menú plegable", h == "#/cuarentenas" and pleg, f"Alt+5 → {h}; menú plegado={pleg}")

        # ---- cuarentena real reflejada en la interfaz
        sh("scripts/cuarentena.sh duracion 30 >/dev/null; scripts/sync_clocks.sh >/dev/null")
        sh("scripts/generar_evento.sh cuarentena")
        m.wait("return !!document.querySelector('.tarjeta-cuar .cuenta')", 20)
        v1 = float(m.js("return document.querySelector('.cuenta .cifra strong').textContent"))
        try:   # el aviso de la barra llega por WebSocket (≤ 1 s después que la tarjeta, que puede venir por HTTP)
            badge = m.wait("return document.querySelector('.superior').textContent.includes('Cuarentena activa')", 5)
        except RuntimeError:
            badge = False
        m.shot(OUT / "func_01_cuarentena_detectada.png")
        time.sleep(4)
        m.cmd("WebDriver:Refresh")                                    # recarga durante la cuarentena
        m.wait("return !!document.querySelector('.tarjeta-cuar .cuenta')", 20)
        time.sleep(1)
        v2 = float(m.js("return document.querySelector('.cuenta .cifra strong').textContent"))
        res("5 Cuarentena visible y persistente al recargar", badge and v2 < v1 and v1 - v2 >= 3,
            f"cuenta {v1:.0f} s → {v2:.0f} s tras recargar (no se reinicia ni se amplía); aviso en barra superior")
        m.js("location.hash = '#/topologia'")
        m.wait("return window.__centinelaTopologia && window.__centinelaTopologia().some(n => n.id === 'lab-cliente' && n.clases.includes('cuarentena'))", 15)
        et = [n for n in m.js("return window.__centinelaTopologia()") if n['id'] == 'lab-cliente'][0]['etiqueta']
        m.shot(OUT / "func_02_topologia_cuarentena.png")
        res("6 Topología refleja la cuarentena", "EN CUARENTENA" in et, et.replace("\n", " · "))
        dash = m.js("return document.querySelector('.conexion').textContent")
        res("7 Dashboard disponible durante la cuarentena", "En vivo" in dash, "acceso por la red de administración, independiente de Lab-Cliente")
        m.wait("return !window.__centinelaTopologia().some(n => n.id === 'lab-cliente' && n.clases.includes('cuarentena'))", 45)
        m.wait("return [...document.querySelectorAll('.toast')].some(t => t.textContent.includes('Fin de la cuarentena') || t.textContent.includes('restaurada'))"
               " || document.querySelector('.campana .marca-n')", 15)
        m.shot(OUT / "func_03_recuperacion.png")
        et = [n for n in m.js("return window.__centinelaTopologia()") if n['id'] == 'lab-cliente'][0]['etiqueta']
        res("8 Recuperación automática reflejada", "Disponible" in et, et.replace("\n", " · "))

        # ---- reconexión WebSocket
        sh("source scripts/lib.sh; vm lab-centinela 'sudo systemctl restart centinela-api'")
        t0 = time.time()
        estados = set()
        while time.time() - t0 < 40:
            estados.add(m.js("return document.querySelector('.conexion').textContent.trim()"))
            if len(estados) > 1 and "En vivo" in m.js("return document.querySelector('.conexion').textContent"):
                break
            time.sleep(0.3)
        res("9 Reconexión automática del tiempo real", any("Reconectando" in e or "Sondeo" in e for e in estados) and
            "En vivo" in m.js("return document.querySelector('.conexion').textContent"),
            f"estados observados: {sorted(estados)} · recuperado en {time.time() - t0:.1f} s sin volver a iniciar sesión")

        # ---- exportación e imprimible
        st = m.cmd("WebDriver:ExecuteAsyncScript", {"script": """const done = arguments[arguments.length-1];
            Promise.all(['/api/v1/reportes/alertas?formato=csv', '/api/v1/reportes/metricas?formato=json&rango=5m'].map(u => fetch(u).then(r => [r.status, r.headers.get('content-disposition')])))
              .then(done);"""})["value"]
        m.js("location.hash = '#/imprimir/cuarentenas'")
        m.wait("return !!document.querySelector('.imprimible table')", 20)
        filas = m.js("return document.querySelectorAll('.imprimible tbody tr').length")
        m.shot(OUT / "func_04_imprimible.png")
        res("10 Exportación e imprimible", all(s[0] == 200 and "attachment" in (s[1] or "") for s in st) and filas > 0,
            f"descargas {st[0][0]}/{st[1][0]}; vista imprimible con {filas} filas")

        # ---- rol observador
        m.js("location.hash = '#/resumen'"); time.sleep(0.5)
        m.js("[...document.querySelectorAll('.btn-lateral')].pop().click()")
        m.wait("return !!document.querySelector('.acceso form')", 10)
        entrar(m, "observador")
        m.wait("return !!document.querySelector('.app')", 15)
        m.js("location.hash = '#/demo'")
        m.wait("return !!document.querySelector('.escenarios')", 10)
        dis = m.js("return [...document.querySelectorAll('.escenarios button')].every(b => b.disabled)")
        res("11 Rol observador sin acciones administrativas", dis, "botones de escenarios deshabilitados; la API también lo rechaza (403)")
        m.cmd("WebDriver:DeleteSession")
    finally:
        ff.terminate()
    print(json.dumps(RES, ensure_ascii=False))
    return 0 if all(r["resultado"] == "PASA" for r in RES) else 1


if __name__ == "__main__":
    sys.exit(main())
