#!/usr/bin/env python3
"""Fase 12 — experimento controlado y reproducible de CENTINELA (solo marcadores BENIGNOS existentes).

A) N demostraciones secuenciales del escenario predefinido «cuarentena» del servidor (DemoRunner):
   marcador benigno SID 9100003 → Suricata → procesador → OS-Ken → DROP prioridad 200 → expiración →
   recuperación. Las mediciones las toma el propio servidor (monitor independiente cada ~0,1 s).
   Entre ejecuciones se exige recuperación completa: sin cuarentenas activas y portal HTTP 200 desde
   Lab-Cliente por la red experimental.
   Durante cada ejecución se muestrea /dispositivos (CPU y RAM reales; el colector las renueva cada ~5 s).
B) M comprobaciones de navegación ordinaria desde Lab-Cliente (sesión real en el portal: inicio, login,
   perfil, cursos, notas, horario, panel, logout) y registro de cualquier cuarentena o alerta resultante.

No modifica nada salvo la duración de cuarentena (cambiada a --duracion y RESTAURADA al final).
Los resultados se guardan en evidence/phase12/ con un identificador de experimento propio: no se mezclan
con ejecuciones históricas (solo se usan demostraciones lanzadas por este script).

  .venv-api/bin/python scripts/experimento_fase12.py [--n 20] [--nav 20] [--duracion 15]
"""
import argparse
import csv
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_cli import sesion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "phase12"
SSH = ["ssh", "-F", str(ROOT / "infrastructure" / "ssh_config")]

NAV = r'''
import json, time, urllib.request, http.cookiejar
B = "http://10.10.0.10"
cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
pasos = []
def req(m, p, body=None):
    h = {"X-Requested-With": "portal"}
    d = None
    if body is not None:
        d = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    t = time.time()
    try:
        r = op.open(urllib.request.Request(B + p, data=d, headers=h, method=m), timeout=5); c = r.status; r.read()
    except urllib.error.HTTPError as e: c = e.code
    except Exception: c = 0
    pasos.append({"ruta": m + " " + p, "codigo": c, "ms": round((time.time() - t) * 1000, 1)})
req("GET", "/"); req("POST", "/api/login", {"usuario": "ana.quispe", "password": "Pinoalto2026"})
for p in ("/api/me", "/api/courses", "/api/grades", "/api/schedule", "/api/dashboard"): req("GET", p)
req("POST", "/api/logout", {})
print(json.dumps(pasos))
'''


def utc(t=None):
    return datetime.fromtimestamp(t or time.time(), timezone.utc).isoformat(timespec="milliseconds")


def sh(*args, timeout=30):
    return subprocess.run(list(args), capture_output=True, text=True, timeout=timeout)


def portal_desde_cliente() -> int:
    r = sh(*SSH, "lab-cliente", "curl -s -o /dev/null -m 3 -w '%{http_code}' http://10.10.0.10/api/health", timeout=15)
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        return 0


class Api:
    def __init__(self):
        self.login()

    def login(self):
        self.c, self.csrf = sesion()

    def req(self, m, p, body=None):
        for _ in range(2):
            r = self.c.request(m, p, json=body, headers={"X-CSRF-Token": self.csrf})
            if r.status_code == 401:
                self.login(); continue
            return r
        return r


class Muestreo(threading.Thread):
    """CPU y RAM reales de las 3 VMs mientras dura una ejecución (lecturas únicas por marca de tiempo)."""
    def __init__(self):
        super().__init__(daemon=True)
        self.api, self.alto, self.lect = Api(), threading.Event(), {}

    def run(self):
        while not self.alto.is_set():
            try:
                for d in self.api.req("GET", "/dispositivos").json()["dispositivos"]:
                    if d.get("ultima_lectura_utc") and d.get("cpu_pct") is not None:
                        self.lect.setdefault(d["nombre"], {})[d["ultima_lectura_utc"]] = (
                            d["cpu_pct"], (d.get("memoria") or {}).get("pct"), (d.get("memoria") or {}).get("usada_bytes"))
            except Exception:  # noqa: BLE001
                pass
            self.alto.wait(1.0)

    def resumen(self, vm):
        v = list(self.lect.get(vm, {}).values())
        if not v:
            return {}
        cpu = [x[0] for x in v]; ram = [x[1] for x in v if x[1] is not None]; mb = [x[2] / 2**20 for x in v if x[2]]
        return {"muestras": len(v), "cpu_media_pct": round(sum(cpu) / len(cpu), 2), "cpu_max_pct": max(cpu),
                "ram_media_pct": round(sum(ram) / len(ram), 2) if ram else None, "ram_max_pct": max(ram) if ram else None,
                "ram_media_mib": round(sum(mb) / len(mb), 1) if mb else None}


def esperar_reposo(api, limite=90):
    """Recuperación completa: sin cuarentenas activas, sin demo en curso y portal 200 desde Lab-Cliente."""
    fin = time.time() + limite
    while time.time() < fin:
        act = api.req("GET", "/cuarentenas").json().get("active", [])
        d = api.req("GET", "/demostraciones/actual").json().get("demo")
        if not act and not (d and d["estado"] == "en_curso") and portal_desde_cliente() == 200:
            return True
        time.sleep(1)
    return False


def una_demo(api, i, exp_id):
    reposo = esperar_reposo(api)
    m = Muestreo(); m.start()
    t0 = time.time()
    reintentos = 0
    r = api.req("POST", "/demostraciones", {"escenario": "cuarentena", "paso_a_paso": False})
    while r.status_code == 409 and reintentos < 3:   # se registra: no se oculta ningún rechazo
        reintentos += 1; time.sleep(2)
        r = api.req("POST", "/demostraciones", {"escenario": "cuarentena", "paso_a_paso": False})
    if r.status_code != 200:
        m.alto.set()
        return {"ejecucion": i, "experimento": exp_id, "resultado": "fallo", "motivo": f"HTTP {r.status_code}: {r.text[:200]}",
                "reposo_previo": reposo, "reintentos_inicio": reintentos}, None
    did = r.json()["demo"]["id"]
    d = None
    while time.time() < t0 + 180:
        d = api.req("GET", "/demostraciones/actual").json()["demo"]
        if d and d["id"] == did and d["estado"] != "en_curso":
            break
        time.sleep(0.5)
    m.alto.set(); m.join(3)
    t = (d or {}).get("tiempos") or {}
    pasos = {p["id"]: p for p in (d or {}).get("pasos", [])}
    ais = (pasos.get("aislamiento") or {}).get("datos") or {}
    rec_ok = esperar_reposo(api, 60)
    fila = {
        "ejecucion": i, "experimento": exp_id, "demo_id": did, "inicio_utc": (d or {}).get("inicio_utc"),
        "fin_utc": (d or {}).get("fin_utc"), "estado_demo": (d or {}).get("estado"),
        "resultado": "exito" if d and d["estado"] == "completada" and rec_ok else "fallo",
        "motivo": "" if d and d["estado"] == "completada" else ((d or {}).get("resultado") or "sin finalizar"),
        "pasos_ok": sum(p["estado"] == "ok" for p in pasos.values()), "pasos_total": len(pasos),
        "deteccion_ms": t.get("deteccion_ms"), "procesamiento_ms": t.get("procesamiento_ms"),
        "aplicacion_openflow_ms": t.get("aplicacion_openflow_ms"), "respuesta_total_ms": t.get("orden_a_politica_ms"),
        "evento_a_politica_ms": t.get("evento_a_politica_ms"),
        "duracion_configurada_s": t.get("duracion_configurada_s"),
        "duracion_efectiva_ms": t.get("duracion_efectiva_politica_ms"),
        "interrupcion_efectiva_ms": t.get("interrupcion_efectiva_ms"),
        "recuperacion_ms": t.get("recuperacion_efectiva_ms"), "sondeos_monitor": t.get("sondeos_monitor"),
        "admin_disponible": ais.get("admin"), "victima_http_desde_centinela": ais.get("victima"),
        "reposo_previo": reposo, "reintentos_inicio": reintentos, "recuperacion_completa_verificada": rec_ok,
    }
    for vm in ("lab-centinela", "lab-victima", "lab-cliente"):
        for k, v in m.resumen(vm).items():
            fila[f"{vm.split('-')[1]}_{k}"] = v
    return fila, d


def navegacion(api, j, exp_id):
    t0 = utc()
    antes = {q["id"] for q in api.req("GET", "/cuarentenas").json().get("history", [])}
    r = subprocess.run(SSH + ["lab-cliente", "python3", "-"], input=NAV, capture_output=True, text=True, timeout=60)
    try:
        pasos = json.loads(r.stdout)
    except ValueError:
        pasos = []
    time.sleep(3)   # margen para que Suricata y el procesador registren cualquier alerta
    qs = api.req("GET", "/cuarentenas").json()
    nuevas = [q for q in qs.get("history", []) + qs.get("active", []) if q["id"] not in antes]
    al = api.c.get("/alertas", params={"desde": t0, "dispositivo": "lab-cliente", "por_pagina": 50}).json()
    codigos = [p["codigo"] for p in pasos]
    ok = len(pasos) == 8 and all(c == 200 for c in codigos) and not nuevas
    return {"comprobacion": j, "experimento": exp_id, "inicio_utc": t0, "peticiones": len(pasos),
            "codigos": " ".join(map(str, codigos)), "tiempo_total_ms": round(sum(p["ms"] for p in pasos), 1),
            "alertas_generadas": al.get("total", 0), "cuarentenas_incorrectas": len(nuevas),
            "cuarentenas_activas_despues": len(qs.get("active", [])), "resultado": "exito" if ok else "fallo",
            "detalle": pasos}


def guardar(exp, filas, navs):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "resultados.json").write_text(json.dumps({**exp, "demostraciones": filas, "navegacion": navs},
                                                    ensure_ascii=False, indent=1))
    if filas:
        claves = list(dict.fromkeys(k for f in filas for k in f))
        with open(OUT / "resultados.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=claves); w.writeheader(); w.writerows(filas)
    if navs:
        with open(OUT / "navegacion.csv", "w", newline="") as fh:
            ks = [k for k in navs[0] if k != "detalle"]
            w = csv.DictWriter(fh, fieldnames=ks, extrasaction="ignore"); w.writeheader(); w.writerows(navs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--nav", type=int, default=20)
    ap.add_argument("--duracion", type=int, default=15)
    a = ap.parse_args()
    exp_id = "fase12-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    print(f"Experimento {exp_id}: {a.n} demostraciones de {a.duracion} s + {a.nav} navegaciones")
    sh("bash", str(ROOT / "scripts" / "sync_clocks.sh"), timeout=60)
    dur_original = 30
    r = sh("bash", str(ROOT / "scripts" / "cuarentena.sh"), "duracion", timeout=60)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    mm = re.search(r"quarantine_duration_s:\s*(\d+)", r.stdout)
    if not mm:
        raise SystemExit("No se pudo leer la duración configurada")
    dur_original = int(mm.group(1))
    exp = {"experimento": exp_id, "inicio_utc": utc(), "duracion_cuarentena_s": a.duracion,
           "duracion_original_s": dur_original, "n_demostraciones": a.n, "n_navegacion": a.nav,
           "escenario": "cuarentena (predefinido, marcador benigno SID 9100003)",
           "monitor": "sondeo HTTP del portal desde Lab-Cliente cada ~0,1 s + latencia de la petición (≤ 3 s)",
           "metricas_vm": "colector de la API (/dispositivos), lectura cada ~5 s"}
    filas, navs, demos = [], [], []
    try:
        r = sh("bash", str(ROOT / "scripts" / "cuarentena.sh"), "duracion", str(a.duracion), timeout=120)
        if r.returncode:
            raise SystemExit(f"No se pudo fijar la duración: {r.stdout}{r.stderr}")
        api = Api()
        for i in range(1, a.n + 1):
            fila, d = una_demo(api, i, exp_id)
            filas.append(fila); demos.append(d)
            print(f"[{i:02d}/{a.n}] {fila['resultado']:5s} det={fila.get('deteccion_ms')} ms resp={fila.get('respuesta_total_ms')} ms "
                  f"dur={fila.get('duracion_efectiva_ms')} ms rec={fila.get('recuperacion_ms')} ms "
                  f"admin={fila.get('admin_disponible')} victima={fila.get('victima_http_desde_centinela')} "
                  f"cpu={fila.get('centinela_cpu_media_pct')}%", flush=True)
            guardar(exp, filas, navs)
        for j in range(1, a.nav + 1):
            n = navegacion(api, j, exp_id)
            navs.append(n)
            print(f"[nav {j:02d}/{a.nav}] {n['resultado']} códigos={n['codigos']} alertas={n['alertas_generadas']} "
                  f"cuarentenas={n['cuarentenas_incorrectas']}", flush=True)
            guardar(exp, filas, navs)
    finally:
        r = sh("bash", str(ROOT / "scripts" / "cuarentena.sh"), "duracion", str(dur_original), timeout=120)
        exp["duracion_restaurada_s"] = dur_original if r.returncode == 0 else None
        exp["fin_utc"] = utc()
        guardar(exp, filas, navs)
        (OUT / "demostraciones_completas.json").write_text(json.dumps(demos, ensure_ascii=False, indent=1))
        print(f"Duración restaurada a {dur_original} s" if r.returncode == 0 else "ATENCIÓN: no se restauró la duración")


if __name__ == "__main__":
    main()
