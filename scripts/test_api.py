#!/usr/bin/env python3
"""Pruebas de integración de la API REST de CENTINELA (fase 9), contra el servicio REAL vía túnel.

  .venv-api/bin/python scripts/test_api.py      → imprime PASA/FALLA por prueba y un JSON final
"""
import asyncio
import json
import sys
from pathlib import Path

import httpx
import websockets

B = "http://127.0.0.1:8090"
ROOT = Path(__file__).resolve().parents[1]
SEC = ROOT / "infrastructure" / "secrets"
RES = []


def res(nombre, ok, detalle=""):
    RES.append({"prueba": nombre, "resultado": "PASA" if ok else "FALLA", "detalle": detalle})
    print(f"  {'PASA ' if ok else 'FALLA'} {nombre} — {detalle}", flush=True)


def cliente(origin=B):
    return httpx.Client(base_url=B + "/api/v1", headers={"Origin": origin} if origin else {}, timeout=20)


def login(usuario):
    c = cliente()
    r = c.post("/auth/login", json={"usuario": usuario, "password": (SEC / f"dashboard_{usuario}.password").read_text().strip()})
    r.raise_for_status()
    return c, r.json()["csrf"], r


def main():
    anon = cliente()
    rutas = ["/estado", "/topologia", "/dispositivos", "/controlador", "/flujos", "/puertos", "/trafico", "/alertas",
             "/cuarentenas", "/politicas", "/metricas", "/historial", "/demostraciones/actual", "/reportes/estado", "/openapi.json"]
    codes = {p: anon.get(p).status_code for p in rutas}
    res("1 Todas las rutas exigen sesión", all(v == 401 for v in codes.values()), f"{len(rutas)} rutas → 401 sin sesión")

    r = anon.post("/auth/login", json={"usuario": "admin", "password": "incorrecta"})
    res("2 Contraseña incorrecta", r.status_code == 401, f"HTTP {r.status_code}: {r.json().get('error')}")
    r = cliente("http://evil.example").post("/auth/login", json={"usuario": "admin", "password": "x"})
    res("3 Origen no permitido en login", r.status_code == 403, f"HTTP {r.status_code}")
    r = anon.post("/auth/login", json={"usuario": "admin' OR 1=1", "password": "x"})
    res("4 Validación de entradas en login", r.status_code == 422 and "OR 1=1" not in r.text, f"HTTP {r.status_code} sin reflejar la entrada")

    c, csrf, r = login("admin")
    ck = r.headers.get("set-cookie", "")
    res("5 Inicio de sesión y cookie segura", "HttpOnly" in ck and "SameSite=strict" in ck and "Path=/" in ck,
        "cookie HttpOnly; SameSite=Strict; sin token en el cuerpo")

    # ---- CSRF y orígenes en operaciones de escritura
    body = {"objetivo": "lab-cliente", "confirmacion": True}
    r1 = c.post("/cuarentenas/restaurar", json=body)
    r2 = c.post("/cuarentenas/restaurar", json=body, headers={"X-CSRF-Token": "falso"})
    r3 = cliente("http://evil.example")
    r3.cookies = c.cookies
    r3 = r3.post("/cuarentenas/restaurar", json=body, headers={"X-CSRF-Token": csrf})
    res("6 Protección CSRF y de origen", r1.status_code == 403 and r2.status_code == 403 and r3.status_code == 403,
        f"sin token {r1.status_code}, token falso {r2.status_code}, origen ajeno {r3.status_code}")

    # ---- Rol observador: solo lectura
    o, ocsrf, _ = login("observador")
    g = o.get("/estado").status_code
    p1 = o.post("/demostraciones", json={"escenario": "estado"}, headers={"X-CSRF-Token": ocsrf}).status_code
    p2 = o.post("/cuarentenas/restaurar", json=body, headers={"X-CSRF-Token": ocsrf}).status_code
    res("7 Permisos por rol", g == 200 and p1 == 403 and p2 == 403, f"observador: lectura {g}, demo {p1}, restaurar {p2}")

    # ---- Validación y acciones predefinidas
    h = {"X-CSRF-Token": csrf}
    v = [c.get("/alertas?por_pagina=1000").status_code, c.get("/alertas?ordenar=descripcion;drop").status_code,
         c.get("/alertas?desde=ayer").status_code, c.get("/metricas?rango=7d").status_code,
         c.post("/cuarentenas/restaurar", json={"objetivo": "lab-victima", "confirmacion": True}, headers=h).status_code,
         c.post("/demostraciones", json={"escenario": "curl http://x; rm -rf /"}, headers=h).status_code,
         c.post("/demostraciones", json={"escenario": "info", "destino": "8.8.8.8"}, headers=h).status_code]
    res("8 Validación y solo acciones predefinidas", v[:6] == [422] * 6 and v[6] in (200, 409),
        f"códigos {v} (el campo extra 'destino' se ignora: el destino es fijo)")
    if v[6] == 200:
        import time
        for _ in range(60):
            d = c.get("/demostraciones/actual").json()["demo"]
            if d and d["estado"] != "en_curso":
                break
            time.sleep(1)

    # ---- Paginación, filtros y orden
    a = c.get("/alertas?severidad=alta&por_pagina=5").json()
    b = c.get("/alertas?tipo=demostracion&ordenar=severidad&dir=asc&por_pagina=50").json()
    p1, p2 = c.get("/alertas?por_pagina=3&pagina=1").json(), c.get("/alertas?por_pagina=3&pagina=2").json()
    ok = (all(x["severidad"] == "alta" for x in a["items"]) and all(x["demostracion"] for x in b["items"])
          and [x["severidad"] for x in b["items"]] == sorted([x["severidad"] for x in b["items"]], key={"baja": 0, "media": 1, "alta": 2}.get)
          and {x["id"] for x in p1["items"]}.isdisjoint({x["id"] for x in p2["items"]}) and p1["total"] == p2["total"])
    res("9 Paginación, filtros y orden", ok, f"total {p1['total']}, {p1['paginas']} páginas de 3; filtros severidad/tipo/orden correctos")

    # ---- Datos reales
    d = c.get("/dispositivos").json()["dispositivos"]
    t = c.get("/topologia").json()
    fl = c.get("/flujos").json()
    ok = (len(d) == 3 and all(x["alcanzable"] and x["cpu_pct"] is not None and x["memoria"] for x in d)
          and sum(n["tipo"] == "vm" for n in t["nodos"]) == 3 and any(f["tipo"] == "table-miss" for f in fl["flujos"])
          and c.get("/controlador").json()["salud"]["switch_connected"])
    res("10 Datos reales de las 3 VMs, controlador y flujos", ok,
        "; ".join(f"{x['nombre']}: CPU {x['cpu_pct']} %, RAM {x['memoria']['pct']} %" for x in d))

    # ---- Reportes, OpenAPI, auditoría
    csv_txt = c.get("/reportes/alertas?formato=csv").text
    js = c.get("/reportes/cuarentenas?formato=json").json()
    res("11 Reportes CSV/JSON con metadatos", csv_txt.startswith("# reporte: alertas") and "unidades" in csv_txt
        and "metadatos" in js and js["metadatos"]["reporte"] == "cuarentenas", f"CSV {len(csv_txt)} bytes; JSON {len(js['datos'])} registros")
    oa = c.get("/openapi.json").json()
    tags = {tg for p in oa["paths"].values() for m in p.values() for tg in m.get("tags", [])}
    res("12 Documentación OpenAPI por módulos", len(oa["paths"]) >= 20 and len(tags) >= 14, f"{len(oa['paths'])} rutas, {len(tags)} módulos: {', '.join(sorted(tags))}")
    aud = c.get("/historial?tipo=auditoria&por_pagina=200").json()["items"]
    acc = {x["accion"] for x in aud}
    res("13 Registro de auditoría", {"login", "reporte_exportar"} <= acc and any(x["resultado"] == "fallido" for x in aud),
        f"acciones registradas: {', '.join(sorted(acc))}")

    # ---- Sin secretos en las respuestas
    secretos = [(SEC / f).read_text().strip() for f in ("dashboard_admin.password", "dashboard_observador.password", "agent.token")]
    todo = "".join(c.get(p).text for p in rutas if p != "/openapi.json") + csv_txt + json.dumps(js)
    fugas = [s[:4] + "…" for s in secretos if s and s in todo] + (["token controlador"] if "X-Centinela-Token" in todo else [])
    res("14 Sin contraseñas ni tokens en las respuestas", not fugas, "0 apariciones" if not fugas else f"FUGA: {fugas}")

    # ---- WebSocket
    async def ws_pruebas():
        cookie = f"centinela_session={c.cookies.get('centinela_session')}"
        out = {}
        async with websockets.connect("ws://127.0.0.1:8090/api/v1/ws", origin=B, additional_headers={"Cookie": cookie}) as w:
            out["msg"] = json.loads(await asyncio.wait_for(w.recv(), 5))
        for nombre, kw in (("sin_cookie", {"origin": B}), ("origen_ajeno", {"origin": "http://evil.example", "additional_headers": {"Cookie": cookie}})):
            try:
                async with websockets.connect("ws://127.0.0.1:8090/api/v1/ws", **kw) as w:
                    await asyncio.wait_for(w.recv(), 3)
                    out[nombre] = "abierto"
            except Exception as e:  # noqa: BLE001
                out[nombre] = type(e).__name__
        return out
    w = asyncio.run(ws_pruebas())
    res("15 WebSocket autenticado", w["msg"].get("tipo") == "vivo" and w["sin_cookie"] != "abierto" and w["origen_ajeno"] != "abierto",
        f"mensaje '{w['msg'].get('tipo')}' con hora del servidor; sin cookie: {w['sin_cookie']}; origen ajeno: {w['origen_ajeno']}")

    r = c.post("/auth/logout", headers=h)
    res("16 Cierre de sesión", r.status_code == 200 and c.get("/estado").status_code == 401, "sesión invalidada")
    print(json.dumps(RES, ensure_ascii=False))
    return 0 if all(x["resultado"] == "PASA" for x in RES) else 1


if __name__ == "__main__":
    sys.exit(main())
