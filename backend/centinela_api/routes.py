"""Rutas de la API REST de CENTINELA (/api/v1), organizadas por módulos (etiquetas OpenAPI)."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__
from .auth import COOKIE, client_ip, require_admin, require_csrf, require_user, token_hash
from .core import LOCAL_PORT, port_key, since_iso
from .db import utc_iso
from .demo import ESCENARIOS, DemoError

api = APIRouter(prefix="/api/v1")
RANGOS = {"5m": 5, "15m": 15, "1h": 60, "24h": 1440}
SEV_ORDEN = {"alta": 3, "media": 2, "baja": 1}
DEMO_SIDS = (9100001, 9100002, 9100003)


def core(request: Request):
    return request.app.state.core


def rango_min(rango: str) -> int:
    if rango not in RANGOS:
        raise HTTPException(422, f"Rango no válido; use {list(RANGOS)}")
    return RANGOS[rango]


# ============================================================ autenticación
class LoginIn(BaseModel):
    usuario: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9._-]+$")
    password: str = Field(min_length=1, max_length=128)


@api.post("/auth/login", tags=["Autenticación"], summary="Iniciar sesión administrativa")
async def login(data: LoginIn, request: Request, response: Response):
    c = core(request)
    origin = request.headers.get("origin")
    if origin and origin not in c.cfg.allowed_origins:
        raise HTTPException(403, "Origen no permitido")
    ip = client_ip(request)
    key = f"{data.usuario}|{ip}"
    if c.limiter.blocked(key):
        c.db.audit(data.usuario, "login", resultado="bloqueado", ip=ip)
        raise HTTPException(429, "Demasiados intentos fallidos. Espere unos minutos.")
    u = await asyncio.to_thread(c.users.check, data.usuario, data.password)
    if not u:
        c.limiter.fail(key)
        c.db.audit(data.usuario, "login", resultado="fallido", ip=ip)
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    c.limiter.clear(key)
    tok, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
    c.db.execute("INSERT INTO sesiones VALUES (?,?,?,?,?,?,?,?)",
                 (token_hash(tok), u["usuario"], u["rol"], csrf, now, now,
                  now + c.cfg.session_absolute_hours * 3600, ip))
    response.set_cookie(COOKIE, tok, httponly=True, samesite="strict", path="/",
                        max_age=c.cfg.session_absolute_hours * 3600)
    c.db.audit(u["usuario"], "login", ip=ip)
    return {"usuario": u["usuario"], "rol": u["rol"], "csrf": csrf}


@api.get("/auth/sesion", tags=["Autenticación"], summary="Sesión actual y token CSRF")
async def sesion(s: dict = Depends(require_user)):
    return {"usuario": s["usuario"], "rol": s["rol"], "csrf": s["csrf"], "expira_utc": utc_iso(s["expira"])}


@api.post("/auth/logout", tags=["Autenticación"], summary="Cerrar sesión")
async def logout(request: Request, response: Response, s: dict = Depends(require_csrf)):
    c = core(request)
    c.db.execute("DELETE FROM sesiones WHERE token_hash=?", (s["token_hash"],))
    c.db.audit(s["usuario"], "logout", ip=client_ip(request))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


# ============================================================ estado general
def _sev_counts(c, desde: str, hasta: str | None = None) -> dict:
    sql = "SELECT severidad, COUNT(*) n FROM alertas WHERE fecha_evento_utc>=?" + (" AND fecha_evento_utc<?" if hasta else "")
    args = (desde, hasta) if hasta else (desde,)
    return {r["severidad"]: r["n"] for r in c.alerts.all(sql + " GROUP BY severidad", args)}


@api.get("/estado", tags=["Estado general"], summary="Resumen del laboratorio e indicadores principales")
async def estado(request: Request, _=Depends(require_user)):
    c = core(request)
    devs = [{"nombre": d["nombre"], "titulo": d["titulo"], "estado": c.device_status(d)} for d in c.cfg.devices]
    disp = sum(d["estado"] in ("disponible", "cuarentena") for d in devs)
    # Alertas de la última hora y la anterior (variación solo si hay historial suficiente)
    h1, h2 = since_iso(60), since_iso(120)
    act = await asyncio.to_thread(_sev_counts, c, h1)
    prev = await asyncio.to_thread(_sev_counts, c, h2, h1)
    primera = await asyncio.to_thread(c.alerts.scalar, "SELECT MIN(fecha_evento_utc) FROM alertas")
    hay_hist = bool(primera) and primera <= h2
    # Tiempo medio de respuesta (detección → política aplicada) de cuarentenas de las últimas 24 h
    r24 = await asyncio.to_thread(c.alerts.one, "SELECT AVG(latencia_politica_ms) m, COUNT(*) n FROM alertas "
                                  "WHERE latencia_politica_ms IS NOT NULL AND fecha_evento_utc>=?", (since_iso(1440),))
    r48 = await asyncio.to_thread(c.alerts.one, "SELECT AVG(latencia_politica_ms) m, COUNT(*) n FROM alertas "
                                  "WHERE latencia_politica_ms IS NOT NULL AND fecha_evento_utc>=? AND fecha_evento_utc<?",
                                  (since_iso(2880), since_iso(1440)))
    q = c.quarantines or {}
    svc = c.snapshot.get("servicios_locales", {})
    problemas = [s for s, v in svc.items() if v != "active"]
    for d in c.cfg.devices:
        st = c.devices_state.get(d["nombre"])
        if st and st["alcanzable"] and st["metricas"]:
            problemas += [f"{s}@{d['nombre']}" for s, v in (st["metricas"].get("servicios") or {}).items() if v != "active"]
    if q.get("active"):
        resumen = f"Cuarentena activa sobre {q['active'][0]['target']}"
        nivel = "cuarentena"
    elif problemas or any(d["estado"] == "sin_conexion" for d in devs):
        resumen, nivel = "Atención: hay componentes no disponibles", "advertencia"
    else:
        resumen, nivel = "Laboratorio operativo: todos los servicios disponibles", "ok"
    return {
        "version": __version__, "hora_servidor": utc_iso(), "resumen": resumen, "nivel": nivel,
        "problemas": problemas, "datos_desde": c.snapshot.get("ts"),
        "indicadores": {
            "dispositivos": {"valor": disp, "total": len(devs), "unidad": "equipos", "contexto": "ahora",
                             "detalle": devs},
            "alertas": {"valor": sum(act.values()), "unidad": "alertas", "contexto": "última hora",
                        "por_severidad": act,
                        "variacion": (sum(act.values()) - sum(prev.values())) if hay_hist else None},
            "cuarentenas": {"valor": len(q.get("active", [])), "unidad": "activas", "contexto": "ahora",
                            "total_aplicadas": (q.get("counters") or {}).get("aplicadas")},
            "respuesta": {"valor": round(r24["m"], 1) if r24 and r24["m"] is not None else None, "unidad": "ms",
                          "contexto": "media 24 h (detección → política)", "n": r24["n"] if r24 else 0,
                          "variacion": (round(r24["m"] - r48["m"], 1) if r24 and r48 and r24["m"] is not None
                                        and r48["m"] is not None and r48["n"] >= 3 and r24["n"] >= 3 else None)},
        },
    }


# ================================================================ topología
@api.get("/topologia", tags=["Topología"], summary="Topología real: 3 VMs, servicios agrupados y enlaces")
async def topologia(request: Request, _=Depends(require_user)):
    c = core(request)
    qt = c.quarantined_targets()
    ctl = c.snapshot.get("controlador") or {}
    sw_ok = any(s.get("connected") for s in ctl.get("switches", []))
    svc_local = c.snapshot.get("servicios_locales", {})
    nodes, edges = [], []
    for d in c.cfg.devices:
        st = c.devices_state.get(d["nombre"]) or {}
        m = st.get("metricas") or {}
        nodes.append({"id": d["nombre"], "tipo": "vm", "titulo": d["titulo"], "funcion": d["funcion"],
                      "ip_exp": d["ip_exp"], "ip_mgmt": d["ip_mgmt"], "mac": d["mac_exp"],
                      "estado": c.device_status(d), "cuarentena": qt.get(d["nombre"]),
                      "cpu": m.get("cpu_pct"), "mem": (m.get("memoria") or {}).get("pct")})
        for s in d.get("servicios_topologia", []):
            est = (svc_local.get(s["unidad"]) if d.get("local") else (m.get("servicios") or {}).get(s["unidad"]))
            nodes.append({"id": s["id"], "tipo": "servicio", "padre": d["nombre"], "titulo": s["titulo"],
                          "rol": s["rol"], "unidad": s["unidad"], "estado": est or "desconocido"})
    nodes.append({"id": "anfitrion", "tipo": "anfitrion", "titulo": "Anfitrión KVM",
                  "funcion": "Estación de administración (libvirt)", "ip_mgmt": "192.168.150.1", "estado": "disponible"})
    pr = c.port_rates
    for d in c.cfg.devices:
        k = port_key(d["puerto_ovs"])
        r = pr.get(k, {})
        if d.get("local"):
            continue
        edges.append({"id": f"exp-{d['nombre']}", "capa": "experimental", "origen": d["nombre"], "destino": "ovs",
                      "titulo": f"{d['interfaz_exp']} ↔ puerto {k} ({r.get('nombre', '')})",
                      "pps": (r.get("rx_pps") or 0) + (r.get("tx_pps") or 0),
                      "Bps": (r.get("rx_Bps") or 0) + (r.get("tx_Bps") or 0), "puerto": k,
                      "bloqueado": d["nombre"] in qt, "stats": r})
    # El puerto LOCAL (10.10.0.1) es interno de Lab-Centinela: sus contadores están en /puertos.
    edges.append({"id": "ctl", "capa": "control", "origen": "osken", "destino": "ovs",
                  "titulo": "OpenFlow 1.3 · tcp:127.0.0.1:6653", "activo": sw_ok, "pps": 0})
    # Cadena de decisión (lógica, dentro de Lab-Centinela): sensor → procesador → controlador
    edges.append({"id": "eve", "capa": "monitorizacion", "origen": "suricata", "destino": "alertas",
                  "titulo": "eve.json (alertas)", "activo": svc_local.get("centinela-alerts") == "active", "pps": 0})
    edges.append({"id": "api-q", "capa": "control", "origen": "alertas", "destino": "osken",
                  "titulo": "API local de cuarentena (token)", "activo": svc_local.get("centinela-controller") == "active", "pps": 0})
    mon = pr.get("10", {})
    edges.append({"id": "mon", "capa": "monitorizacion", "origen": "ovs", "destino": "suricata",
                  "titulo": "Espejo mon-exp → mon0", "pps": mon.get("tx_pps") or 0, "Bps": mon.get("tx_Bps") or 0})
    for d in c.cfg.devices:
        st = c.devices_state.get(d["nombre"]) or {}
        edges.append({"id": f"mgmt-{d['nombre']}", "capa": "administracion", "origen": "anfitrion",
                      "destino": d["nombre"], "titulo": f"Gestión {d['ip_mgmt']}", "activo": st.get("alcanzable", False)})
    return {"nodos": nodes, "enlaces": edges, "switch_conectado": sw_ok, "hora_servidor": utc_iso(),
            "nota": "Animación proporcional a la variación real de los contadores de puertos OpenFlow"}


# ============================================================== dispositivos
@api.get("/dispositivos", tags=["Dispositivos"], summary="Las tres VMs con métricas reales")
async def dispositivos(request: Request, _=Depends(require_user)):
    c = core(request)
    out = []
    qt = c.quarantined_targets()
    for d in c.cfg.devices:
        st = c.devices_state.get(d["nombre"]) or {}
        m = st.get("metricas") or {}
        ifc = (m.get("interfaces") or {}).get(d["interfaz_exp"]) or {}
        out.append({"nombre": d["nombre"], "titulo": d["titulo"], "funcion": d["funcion"], "ip_mgmt": d["ip_mgmt"],
                    "ip_exp": d["ip_exp"], "mac": d["mac_exp"], "puerto_ovs": port_key(d["puerto_ovs"]),
                    "estado": c.device_status(d), "cuarentena": qt.get(d["nombre"]),
                    "alcanzable": st.get("alcanzable"), "ultima_lectura_utc": utc_iso(st["ts"]) if st.get("ts") else None,
                    "cpu_pct": m.get("cpu_pct"), "nucleos": m.get("nucleos"), "carga": m.get("carga"),
                    "memoria": m.get("memoria"), "disco": m.get("disco"), "uptime_s": m.get("uptime_s"),
                    "interfaz_exp": d["interfaz_exp"], "rx_bytes": ifc.get("rx_bytes"), "tx_bytes": ifc.get("tx_bytes"),
                    "rx_Bps": st.get("exp_rx_Bps"), "tx_Bps": st.get("exp_tx_Bps"),
                    "interfaces": m.get("interfaces"), "servicios": m.get("servicios") or {}})
    return {"dispositivos": out}


# ============================================================== controlador
@api.get("/controlador", tags=["Controlador"], summary="Estado del controlador OS-Ken")
async def controlador(request: Request, _=Depends(require_user)):
    c = core(request)
    st, health = await c.ctl("/v1/status"), await c.ctl("/health")
    if st is None:
        raise HTTPException(503, "Controlador no disponible")
    return {"estado": st, "salud": health}


def _flow_tipo(f: dict) -> str:
    if f["cookie"] == "0xce4711":
        return "cuarentena"
    if f["priority"] == 0:
        return "table-miss"
    if f["priority"] == 100:
        return "monitor"
    if f["priority"] == 90:
        return "origen ajeno"
    return "reenvío aprendido"


@api.get("/flujos", tags=["Flujos OpenFlow"], summary="Flujos instalados (última consulta de estadísticas)")
async def flujos(request: Request, _=Depends(require_user)):
    fl = await core(request).ctl("/v1/flows")
    if fl is None:
        raise HTTPException(503, "Controlador no disponible")
    out = [{**f, "tipo": _flow_tipo(f)} for lst in fl["flows"].values() for f in lst]
    return {"flujos": out, "total": len(out)}


@api.get("/puertos", tags=["Puertos"], summary="Puertos del switch con contadores y tasas")
async def puertos(request: Request, _=Depends(require_user)):
    c = core(request)
    return {"puertos": [{"puerto": k, **v} for k, v in sorted(c.port_rates.items())], "hora_servidor": utc_iso()}


def _series(c, prefijo: list[str], minutos: int, buckets: int = 120) -> dict:
    desde = int(time.time() - minutos * 60)
    paso = max(5, minutos * 60 // buckets)
    out = {}
    for serie in prefijo:
        rows = c.db.all("SELECT (ts/?)*? AS t, AVG(valor) v FROM metricas WHERE serie=? AND ts>=? GROUP BY t ORDER BY t",
                        (paso, paso, serie, desde))
        out[serie] = [[r["t"], round(r["v"], 3)] for r in rows]
    return {"desde": desde, "paso_s": paso, "series": out}


@api.get("/trafico", tags=["Tráfico"], summary="Paquetes y bytes por segundo por puerto (histórico)")
async def trafico(request: Request, rango: str = "15m", _=Depends(require_user)):
    c = core(request)
    m = rango_min(rango)
    names = [f"p{p}.{f}" for p in ("1", "2", "LOCAL", "10") for f in ("rx_pps", "tx_pps", "rx_Bps", "tx_Bps")]
    return await asyncio.to_thread(_series, c, names, m)


# ================================================================== alertas
ORDEN = {"fecha": "fecha_evento_utc", "severidad": "CASE severidad WHEN 'alta' THEN 3 WHEN 'media' THEN 2 ELSE 1 END",
         "sid": "sid", "estado": "estado", "origen": "ip_origen"}


def _alert_where(c, q, severidad, desde, hasta, dispositivo, tipo, estado) -> tuple[str, list, dict]:
    w, a = [], []
    filtros = {}
    if q:
        w.append("(descripcion LIKE ? OR ip_origen LIKE ? OR ip_destino LIKE ? OR CAST(sid AS TEXT) LIKE ? OR id LIKE ?)")
        a += [f"%{q}%"] * 5
        filtros["texto"] = q
    if severidad:
        sev = [s for s in severidad.split(",") if s in SEV_ORDEN]
        if sev:
            w.append(f"severidad IN ({','.join('?' * len(sev))})")
            a += sev
            filtros["severidad"] = sev
    for campo, val, op in (("desde", desde, ">="), ("hasta", hasta, "<")):
        if val:
            try:
                v = datetime.fromisoformat(val.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat(timespec="milliseconds")
            except ValueError:
                raise HTTPException(422, f"Fecha '{campo}' no válida (ISO 8601)")
            w.append(f"fecha_evento_utc {op} ?")
            a.append(v)
            filtros[campo] = v
    if dispositivo:
        d = c.cfg.device(dispositivo)
        if not d:
            raise HTTPException(422, "Dispositivo desconocido")
        w.append("(ip_origen IN (?,?) OR ip_destino IN (?,?))")
        a += [d["ip_exp"], d["ip_mgmt"], d["ip_exp"], d["ip_mgmt"]]
        filtros["dispositivo"] = dispositivo
    if tipo in ("demostracion", "otros"):
        w.append(("sid IN (?,?,?)" if tipo == "demostracion" else "sid NOT IN (?,?,?)"))
        a += list(DEMO_SIDS)
        filtros["tipo"] = tipo
    if estado:
        w.append("estado = ?")
        a.append(estado)
        filtros["estado"] = estado
    return (" WHERE " + " AND ".join(w)) if w else "", a, filtros


def _enrich(c, r: dict) -> dict:
    src, dst = c.cfg.device_by_ip(r["ip_origen"]), c.cfg.device_by_ip(r["ip_destino"])
    r["dispositivo_origen"] = src["nombre"] if src else None
    r["dispositivo_destino"] = dst["nombre"] if dst else None
    r["demostracion"] = r["sid"] in DEMO_SIDS
    return r


@api.get("/alertas", tags=["Alertas"], summary="Alertas con búsqueda, filtros, orden y paginación")
async def alertas(request: Request, q: str | None = Query(None, max_length=80), severidad: str | None = None,
                  desde: str | None = None, hasta: str | None = None, dispositivo: str | None = None,
                  tipo: Literal["todas", "demostracion", "otros"] = "todas", estado: str | None = Query(None, max_length=20),
                  ordenar: Literal["fecha", "severidad", "sid", "estado", "origen"] = "fecha",
                  dir: Literal["asc", "desc"] = "desc", pagina: int = Query(1, ge=1, le=100000),
                  por_pagina: int = Query(25, ge=1, le=200), _=Depends(require_user)):
    c = core(request)
    where, args, filtros = _alert_where(c, q, severidad, desde, hasta, dispositivo, tipo, estado)
    total = await asyncio.to_thread(c.alerts.scalar, f"SELECT COUNT(*) FROM alertas{where}", args)
    rows = await asyncio.to_thread(c.alerts.all,
                                   f"SELECT * FROM alertas{where} ORDER BY {ORDEN[ordenar]} {dir.upper()}, fecha_ingesta_utc DESC "
                                   f"LIMIT ? OFFSET ?", args + [por_pagina, (pagina - 1) * por_pagina])
    return {"items": [_enrich(c, r) for r in rows], "total": total, "pagina": pagina, "por_pagina": por_pagina,
            "paginas": max(1, -(-total // por_pagina)), "filtros": filtros, "orden": [ordenar, dir]}


@api.get("/alertas/{aid}", tags=["Alertas"], summary="Detalle de una alerta con su línea temporal")
async def alerta(aid: str, request: Request, _=Depends(require_user)):
    c = core(request)
    if not aid.isalnum() or len(aid) > 40:
        raise HTTPException(422, "Identificador no válido")
    r = await asyncio.to_thread(c.alerts.one, "SELECT * FROM alertas WHERE id=?", (aid,))
    if not r:
        raise HTTPException(404, "Alerta no encontrada")
    r = _enrich(c, r)
    etapas = [{"etapa": "Detección", "utc": r["fecha_evento_utc"], "detalle": f"Suricata SID {r['sid']} sobre mon0"},
              {"etapa": "Procesamiento", "utc": r["fecha_ingesta_utc"],
               "detalle": f"Ingerida {r['latencia_deteccion_ms']} ms después; procesada en {r['tiempo_procesamiento_ms']} ms"},
              {"etapa": "Decisión de política", "utc": r["fecha_ingesta_utc"],
               "detalle": f"Política «{r['politica']}» → estado «{r['estado']}» ({r['accion']})"}]
    cuar = rec = None
    if r.get("cuarentena_id"):
        qs = await c.ctl("/v1/quarantines") or {}
        cuar = next((x for x in qs.get("active", []) + qs.get("history", []) if x["id"] == r["cuarentena_id"]), None)
        rec = c.db.one("SELECT * FROM recuperaciones WHERE cuarentena_id=?", (r["cuarentena_id"],))
        if cuar:
            etapas.append({"etapa": "Aplicación", "utc": cuar.get("extra", {}).get("applied_utc"),
                           "detalle": f"Flujos DROP prioridad 200 en {cuar.get('apply_ms')} ms · {cuar['duration_s']} s"})
            if cuar.get("ended_utc"):
                etapas.append({"etapa": "Recuperación", "utc": (rec or {}).get("recuperado_utc") or cuar["ended_utc"],
                               "detalle": (f"Fin «{cuar['end_reason']}»; conectividad comprobada "
                                           f"{rec['recuperacion_ms']} ms después" if rec else f"Fin «{cuar['end_reason']}»")})
    return {"alerta": r, "etapas": etapas, "cuarentena": cuar, "recuperacion": rec}


# =============================================================== cuarentenas
@api.get("/cuarentenas", tags=["Cuarentenas"], summary="Cuarentenas activas e historial (tiempo del servidor)")
async def cuarentenas(request: Request, _=Depends(require_user)):
    c = core(request)
    q = await c.ctl("/v1/quarantines")
    if q is None:
        raise HTTPException(503, "Controlador no disponible")
    recs = {r["cuarentena_id"]: r for r in c.db.all("SELECT * FROM recuperaciones")}
    for h in q["history"]:
        h["recuperacion"] = recs.get(h["id"])
        ap, en = h.get("extra", {}).get("applied_utc"), h.get("ended_utc")
        h["duracion_efectiva_ms"] = (round((datetime.fromisoformat(en) - datetime.fromisoformat(ap)).total_seconds() * 1000)
                                     if ap and en else None)
    return {**q, "hora_servidor": utc_iso()}


class RestoreIn(BaseModel):
    objetivo: Literal["lab-cliente"]
    confirmacion: Literal[True]


@api.post("/cuarentenas/restaurar", tags=["Cuarentenas"], summary="Restauración manual autorizada (rol admin)")
async def restaurar(data: RestoreIn, request: Request, s: dict = Depends(require_admin)):
    c = core(request)
    code, resp = await c.ctl_post("/v1/quarantines/release",
                                  {"target": data.objetivo, "requested_by": f"dashboard:{s['usuario']}"})
    c.db.audit(s["usuario"], "cuarentena_restaurar", data.objetivo, resp, "ok" if code == 200 else f"error {code}",
               client_ip(request))
    if code != 200:
        raise HTTPException(code if code in (404, 409) else 502, resp.get("error", "No se pudo restaurar"))
    c.watch_recovery(resp["released"]["id"], data.objetivo)
    return resp


# ================================================================ políticas
@api.get("/politicas", tags=["Políticas"], summary="Políticas configuradas (procesador y controlador)")
async def politicas(request: Request, _=Depends(require_user)):
    c = core(request)
    import yaml
    with open(c.cfg.alerts_config, encoding="utf-8") as fh:
        a = yaml.safe_load(fh)
    q = await c.ctl("/v1/quarantines") or {}
    st = await c.ctl("/v1/status") or {}
    return {"reglas": [{"sid": int(k), **v} for k, v in a.get("rules", {}).items()],
            "politica_por_defecto": a.get("default_policy"), "sids_cuarentena": a.get("quarantine_authorized_sids"),
            "duracion_cuarentena_s": a.get("quarantine_duration_s"), "edad_maxima_evento_s": a.get("max_event_age_s"),
            "controlador": st.get("controller", {}).get("policy"), "cuarentena": q.get("config")}


# ================================================================= métricas
@api.get("/metricas", tags=["Métricas"], summary="Series históricas reales y agregados del periodo")
async def metricas(request: Request, rango: str = "15m", _=Depends(require_user)):
    c = core(request)
    m = rango_min(rango)
    names = [f"h.{d['nombre']}.{f}" for d in c.cfg.devices for f in ("cpu", "mem", "exp_rx_Bps", "exp_tx_Bps")]
    names += [f"p{p}.{f}" for p in ("1", "2") for f in ("rx_pps", "tx_pps", "rx_Bps", "tx_Bps")]
    names += ["suricata.pps", "ctl.packet_in_ps"]
    series = await asyncio.to_thread(_series, c, names, m)
    desde_iso = since_iso(m)
    # Disponibilidad: % de muestras "activo" por servicio en el periodo
    disp = c.db.all("SELECT serie, AVG(valor)*100 pct, COUNT(*) n FROM metricas WHERE ts>=? AND "
                    "(serie LIKE 's.%' OR serie LIKE 'h.%.up') GROUP BY serie", (int(time.time() - m * 60),))
    paso = max(60, m * 60 // 30)
    por_periodo = await asyncio.to_thread(
        c.alerts.all, "SELECT CAST(strftime('%s', fecha_evento_utc) AS INTEGER)/? * ? AS t, severidad, COUNT(*) n "
        "FROM alertas WHERE fecha_evento_utc>=? GROUP BY t, severidad ORDER BY t", (paso, paso, desde_iso))
    sev = await asyncio.to_thread(_sev_counts, c, desde_iso)
    resp = await asyncio.to_thread(c.alerts.all, "SELECT fecha_evento_utc t, latencia_politica_ms v FROM alertas "
                                   "WHERE latencia_politica_ms IS NOT NULL AND fecha_evento_utc>=? ORDER BY t", (desde_iso,))
    recs = c.db.all("SELECT fin_utc t, recuperacion_ms v, motivo_fin FROM recuperaciones WHERE fin_utc>=? ORDER BY t",
                    (desde_iso,))
    q = await c.ctl("/v1/quarantines") or {}
    cq = [h for h in q.get("history", []) if (h.get("started_utc") or "") >= desde_iso]
    return {"rango": rango, "series": series, "disponibilidad": disp,
            "alertas_por_severidad": sev, "alertas_por_periodo": {"paso_s": paso, "datos": por_periodo},
            "cuarentenas_periodo": {"total": len(cq) + len(q.get("active", [])),
                                    "por_fin": {k: sum(1 for h in cq if h["end_reason"] == k) for k in {h["end_reason"] for h in cq}}},
            "tiempos_respuesta_ms": resp, "tiempos_recuperacion_ms": recs,
            "procesador": (c.snapshot.get("procesador") or {}).get("procesador"),
            "sensor": (c.snapshot.get("procesador") or {}).get("sensor_suricata"),
            "recursos": (c.snapshot.get("procesador") or {}).get("recursos"),
            "nota": "Valores medidos en tiempo real; sin datos suficientes se devuelven series vacías"}


# ================================================================ historial
@api.get("/historial", tags=["Historial"], summary="Eventos del controlador, auditoría, cuarentenas y demostraciones")
async def historial(request: Request, tipo: Literal["eventos", "auditoria", "cuarentenas", "demostraciones"] = "eventos",
                    pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=1, le=200), _=Depends(require_user)):
    c = core(request)
    if tipo == "eventos":
        ev = (await c.ctl("/v1/events?limit=500") or {}).get("events", [])[::-1]
        items, total = ev[(pagina - 1) * por_pagina: pagina * por_pagina], len(ev)
    elif tipo == "auditoria":
        total = c.db.one("SELECT COUNT(*) n FROM auditoria")["n"]
        items = c.db.all("SELECT * FROM auditoria ORDER BY id DESC LIMIT ? OFFSET ?", (por_pagina, (pagina - 1) * por_pagina))
    elif tipo == "cuarentenas":
        q = await cuarentenas(request)
        items, total = q["history"][(pagina - 1) * por_pagina: pagina * por_pagina], len(q["history"])
    else:
        total = c.db.one("SELECT COUNT(*) n FROM demostraciones")["n"]
        items = c.db.all("SELECT * FROM demostraciones ORDER BY inicio_utc DESC LIMIT ? OFFSET ?",
                         (por_pagina, (pagina - 1) * por_pagina))
        for i in items:
            i["pasos"], i["tiempos"] = json.loads(i["pasos"] or "[]"), json.loads(i["tiempos"] or "{}")
    return {"tipo": tipo, "items": items, "total": total, "pagina": pagina, "por_pagina": por_pagina}


# =========================================================== demostraciones
class DemoIn(BaseModel):
    escenario: Literal["estado", "info", "advertencia", "cuarentena", "completa"]
    paso_a_paso: bool = False


@api.get("/demostraciones/actual", tags=["Demostraciones"], summary="Demostración en curso o última")
async def demo_actual(request: Request, _=Depends(require_user)):
    c = core(request)
    return {"demo": c.demo.public(), "escenarios": list(ESCENARIOS)}


@api.post("/demostraciones", tags=["Demostraciones"], summary="Iniciar un escenario PREDEFINIDO (rol admin)")
async def demo_iniciar(data: DemoIn, request: Request, s: dict = Depends(require_admin)):
    c = core(request)
    try:
        d = await c.demo.start(data.escenario, data.paso_a_paso, s["usuario"])
    except DemoError as exc:
        c.db.audit(s["usuario"], "demostracion_inicio", data.escenario, str(exc), "rechazada", client_ip(request))
        raise HTTPException(409, str(exc))
    c.db.audit(s["usuario"], "demostracion_inicio", data.escenario,
               {"id": d["id"], "paso_a_paso": data.paso_a_paso}, ip=client_ip(request))
    return {"demo": d}


@api.post("/demostraciones/actual/continuar", tags=["Demostraciones"], summary="Avanzar en modo paso a paso")
async def demo_continuar(request: Request, s: dict = Depends(require_admin)):
    if not core(request).demo.proceed():
        raise HTTPException(409, "La demostración no está esperando")
    return {"ok": True}


@api.post("/demostraciones/actual/cancelar", tags=["Demostraciones"], summary="Cancelar y restaurar al cliente")
async def demo_cancelar(request: Request, s: dict = Depends(require_admin)):
    c = core(request)
    r = await c.demo.cancel(s["usuario"])
    if r is None:
        raise HTTPException(409, "No hay demostración en curso")
    c.db.audit(s["usuario"], "demostracion_cancelar", "", r, ip=client_ip(request))
    return r


# ================================================================= reportes
def _csv(rows: list[dict], meta: dict) -> str:
    buf = io.StringIO()
    for k, v in meta.items():
        buf.write(f"# {k}: {v}\n")
    if rows:
        cols = list(rows[0].keys())
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in r.items()})
    return buf.getvalue()


@api.get("/reportes/{tipo}", tags=["Reportes"], summary="Exportación CSV/JSON (sin datos sensibles)")
async def reporte(tipo: Literal["alertas", "cuarentenas", "metricas", "demostraciones", "estado"], request: Request,
                  formato: Literal["csv", "json"] = "json", rango: str = "1h", q: str | None = Query(None, max_length=80),
                  severidad: str | None = None, desde: str | None = None, hasta: str | None = None,
                  dispositivo: str | None = None, tipo_alerta: Literal["todas", "demostracion", "otros"] = "todas",
                  s: dict = Depends(require_user)):
    c = core(request)
    meta = {"reporte": tipo, "generado_utc": utc_iso(), "generado_por": s["usuario"], "zona_presentacion": "America/Lima",
            "origen": "CENTINELA (datos reales del laboratorio)"}
    if tipo == "alertas":
        where, args, filtros = _alert_where(c, q, severidad, desde, hasta, dispositivo, tipo_alerta, None)
        rows = [_enrich(c, r) for r in await asyncio.to_thread(
            c.alerts.all, f"SELECT * FROM alertas{where} ORDER BY fecha_evento_utc DESC LIMIT 5000", args)]
        meta.update(filtros=json.dumps(filtros, ensure_ascii=False),
                    unidades="tiempos en ms; fechas en UTC (ISO 8601)", registros=len(rows))
    elif tipo == "cuarentenas":
        rows = (await cuarentenas(request))["history"]
        rows = [{k: v for k, v in r.items() if k != "extra"} | {"aplicada_utc": r.get("extra", {}).get("applied_utc"),
                                                               "recuperacion_ms": (r.get("recuperacion") or {}).get("recuperacion_ms")}
                for r in rows]
        meta.update(unidades="duración en s; tiempos en ms; fechas UTC", registros=len(rows))
    elif tipo == "metricas":
        m = rango_min(rango)
        rows = c.db.all("SELECT ts, serie, valor FROM metricas WHERE ts>=? ORDER BY ts, serie", (int(time.time() - m * 60),))
        for r in rows:
            r["fecha_utc"] = utc_iso(r["ts"])
        meta.update(periodo=rango, unidades="*_pps paquetes/s; *_Bps bytes/s; cpu/mem %; *.up 1=activo",
                    registros=len(rows))
    elif tipo == "demostraciones":
        rows = c.db.all("SELECT * FROM demostraciones ORDER BY inicio_utc DESC LIMIT 500")
        for r in rows:
            r["tiempos"] = json.loads(r["tiempos"] or "{}")
            r["pasos"] = [{"paso": p["titulo"], "estado": p["estado"]} for p in json.loads(r["pasos"] or "[]")]
        meta.update(unidades="tiempos en ms salvo duracion_configurada_s", registros=len(rows))
    else:
        rows = [{"seccion": "estado", **(await estado(request))},
                {"seccion": "dispositivos", "datos": (await dispositivos(request))["dispositivos"]}]
    nombre = f"centinela-{tipo}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    c.db.audit(s["usuario"], "reporte_exportar", tipo, {"formato": formato}, ip=client_ip(request))
    if formato == "json":
        return JSONResponse({"metadatos": meta, "datos": rows},
                            headers={"Content-Disposition": f'attachment; filename="{nombre}.json"'})
    return StreamingResponse(iter([_csv(rows, meta)]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}.csv"'})
