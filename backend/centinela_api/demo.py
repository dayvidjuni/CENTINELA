"""Motor de demostraciones del dashboard (equivalente seguro de scripts/demo_seguridad.sh).

- Solo escenarios PREDEFINIDOS; los marcadores benignos los envía Lab-Cliente (su agente) por la
  red experimental, nunca la API directamente: no hay atajos que salten la SDN.
- Una demostración a la vez; no empieza si ya hay una cuarentena activa.
- Se ejecuta en el servidor: cerrar el navegador no la interrumpe y la cuarentena caduca sola.
- Cada paso se marca solo cuando el backend lo confirma con datos reales.
- Las MEDICIONES no dependen del ritmo del expositor: un monitor independiente sondea el portal
  desde Lab-Cliente cada ~0,1 s desde antes del marcador, y las verificaciones posteriores al
  marcador se ejecutan sin esperar a «continuar» (en modo paso a paso solo se pausa ANTES de
  generar cada evento).
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from datetime import datetime

from .core import parse_iso
from .db import utc_iso

TITULOS = {
    "estado": "Estado del laboratorio",
    "portal": "Portal académico disponible desde Lab-Cliente",
    "info": "Evento informativo benigno",
    "advertencia": "Advertencia benigna",
    "marcador": "Evento generado: marcador autorizado de cuarentena",
    "deteccion": "Detección de Suricata",
    "politica": "Evaluación de política",
    "aplicacion": "Aplicación de cuarentena (OpenFlow)",
    "aislamiento": "Aislamiento verificado · administración disponible",
    "cuenta": "Cuenta regresiva",
    "recuperacion": "Recuperación automática",
    "resultado": "Resultado final",
}
ESCENARIOS = {
    "estado": ["estado", "resultado"],
    "info": ["estado", "info", "resultado"],
    "advertencia": ["estado", "advertencia", "resultado"],
    "cuarentena": ["estado", "portal", "marcador", "deteccion", "politica", "aplicacion", "aislamiento",
                   "cuenta", "recuperacion", "resultado"],
    "completa": ["estado", "portal", "info", "advertencia", "marcador", "deteccion", "politica", "aplicacion",
                 "aislamiento", "cuenta", "recuperacion", "resultado"],
}
PAUSABLES = {"portal", "info", "advertencia", "marcador", "resultado"}   # solo antes de actuar
CRITICOS = {"marcador", "deteccion", "politica", "aplicacion", "aislamiento", "cuenta", "recuperacion"}


class DemoError(Exception):
    pass


class DemoRunner:
    def __init__(self, core):
        self.core = core
        self.lock = asyncio.Lock()
        self.current: dict | None = None
        self.task: asyncio.Task | None = None
        self._continue = asyncio.Event()
        self._cancel = False
        self.monitor: list[tuple[float, int]] = []
        self._monitor_task: asyncio.Task | None = None
        self.q_started: dict | None = None
        core.db.execute("UPDATE demostraciones SET estado='interrumpida', fin_utc=? WHERE estado IN ('en_curso','esperando')",
                        (utc_iso(),))

    # ------------------------------------------------------------- público
    def public(self) -> dict | None:
        return self.current

    async def start(self, escenario: str, paso_a_paso: bool, usuario: str) -> dict:
        if escenario not in ESCENARIOS:
            raise DemoError("Escenario no permitido")
        if self.lock.locked():
            raise DemoError("Ya hay una demostración en curso")
        if escenario in ("cuarentena", "completa"):
            # Estado REAL del controlador (no la copia del bucle en vivo, que puede tener ~1 s de retraso
            # y rechazaba una demostración lanzada justo al terminar la anterior).
            q = await self.core.ctl("/v1/quarantines")
            if q is not None:
                self.core.quarantines = q
            if (q if q is not None else (self.core.quarantines or {})).get("active"):
                raise DemoError("Hay una cuarentena activa: espere a que termine antes de iniciar otra demostración")
        self._cancel = False
        self._continue.clear()
        self.monitor = []
        self.q_started = None
        did = uuid.uuid4().hex[:12]
        self.current = {"id": did, "escenario": escenario, "modo": "paso_a_paso" if paso_a_paso else "automatico",
                        "usuario": usuario, "inicio_utc": utc_iso(), "fin_utc": None, "estado": "en_curso",
                        "esperando": False, "paso_actual": None,
                        "pasos": [{"id": p, "titulo": TITULOS[p], "estado": "pendiente", "detalle": "",
                                   "datos": {}, "inicio_utc": None, "fin_utc": None}
                                  for p in ESCENARIOS[escenario]],
                        "tiempos": {}, "resultado": None}
        self.core.db.execute("INSERT INTO demostraciones(id, escenario, modo, usuario, inicio_utc, estado) VALUES (?,?,?,?,?,?)",
                             (did, escenario, self.current["modo"], usuario, self.current["inicio_utc"], "en_curso"))
        self.task = asyncio.create_task(self._run())
        return self.current

    def proceed(self):
        if self.current and self.current.get("esperando"):
            self._continue.set()
            return True
        return False

    async def cancel(self, usuario: str) -> dict | None:
        if not self.current or self.current["estado"] not in ("en_curso",):
            return None
        self._cancel = True
        self._continue.set()
        released = None
        if self.q_started and self.core.quarantined_targets().get("lab-cliente"):
            code, data = await self.core.ctl_post("/v1/quarantines/release",
                                                  {"target": "lab-cliente", "requested_by": f"dashboard:{usuario} (cancelación de demostración)"})
            released = code
            if code == 200:
                self.core.watch_recovery(data["released"]["id"], "lab-cliente")
        return {"cancelada": True, "restauracion": released}

    # ------------------------------------------------------------ ejecución
    def _step(self, sid: str) -> dict:
        return next(p for p in self.current["pasos"] if p["id"] == sid)

    async def _push(self):
        self.core.db.execute("UPDATE demostraciones SET pasos=?, tiempos=?, estado=?, fin_utc=?, resultado=? WHERE id=?",
                             (json.dumps(self.current["pasos"], ensure_ascii=False),
                              json.dumps(self.current["tiempos"], ensure_ascii=False), self.current["estado"],
                              self.current["fin_utc"], self.current["resultado"], self.current["id"]))
        await self.core.broadcast({"tipo": "demo", "demo": self.current})

    async def _wait_continue(self, sid: str):
        self.current["esperando"] = True
        self.current["paso_actual"] = sid
        await self._push()
        try:
            await asyncio.wait_for(self._continue.wait(), timeout=900)
        except asyncio.TimeoutError:
            self._cancel = True
        self._continue.clear()
        self.current["esperando"] = False

    async def _run(self):
        async with self.lock:
            fallo = None
            try:
                pasos = [p["id"] for p in self.current["pasos"]]
                for sid in pasos:
                    if self._cancel:
                        raise DemoError("Demostración cancelada")
                    if self.current["modo"] == "paso_a_paso" and sid in PAUSABLES and sid != pasos[0]:
                        await self._wait_continue(sid)
                        if self._cancel:
                            raise DemoError("Demostración cancelada")
                    st = self._step(sid)
                    st["estado"], st["inicio_utc"] = "en_curso", utc_iso()
                    self.current["paso_actual"] = sid
                    await self._push()
                    try:
                        ok, detalle, datos = await getattr(self, f"_s_{sid}")()
                    except DemoError as exc:
                        ok, detalle, datos = False, str(exc), {}
                    st.update(estado="ok" if ok else "fallo", detalle=detalle, datos=datos, fin_utc=utc_iso())
                    await self._push()
                    if not ok and sid not in ("resultado",):
                        fallo = f"{TITULOS[sid]}: {detalle}"
                        break
            except DemoError as exc:
                fallo = str(exc)
            except Exception as exc:  # noqa: BLE001
                fallo = f"error interno: {exc.__class__.__name__}"
            finally:
                if self._monitor_task:
                    self._monitor_task.cancel()
                for p in self.current["pasos"]:
                    if p["estado"] in ("pendiente", "en_curso"):
                        p["estado"] = "omitido" if p["estado"] == "pendiente" else "fallo"
                self.current["estado"] = "cancelada" if self._cancel else ("fallida" if fallo else "completada")
                self.current["resultado"] = fallo or "Todas las comprobaciones superadas"
                self.current["fin_utc"] = utc_iso()
                self.current["esperando"] = False
                self.current["paso_actual"] = None
                self.core.db.audit(self.current["usuario"], "demostracion_fin", self.current["escenario"],
                                   {"id": self.current["id"], "estado": self.current["estado"],
                                    "resultado": self.current["resultado"]})
                await self._push()

    # --------------------------------------------------------- utilidades
    def cliente(self):
        return self.core.cfg.device("lab-cliente")

    async def _probe(self) -> tuple[float, int]:
        t0 = time.time()
        code, r = await self.core.agent(self.cliente(), "/v1/demo/portal", timeout=3)
        t1 = time.time()
        return (t0 + t1) / 2, (r or {}).get("codigo", 0) if code == 200 else -1

    async def _monitor_loop(self):
        while True:
            self.monitor.append(await self._probe())
            await asyncio.sleep(0.1)

    def _monitor_result(self) -> tuple[float | None, float | None]:
        first_fail = next((t for t, c in self.monitor if c not in (200, -1)), None)
        first_ok = next((t for t, c in self.monitor if first_fail and t > first_fail and c == 200), None)
        return first_fail, first_ok

    async def _marker(self, tipo: str) -> dict:
        code, r = await self.core.agent(self.cliente(), "/v1/demo/marcador", "POST", {"tipo": tipo}, timeout=6)
        if code != 200 or not r:
            raise DemoError("Lab-Cliente no pudo enviar el marcador (agente no disponible)")
        return r

    async def _alert(self, sid: int, desde: str, timeout: float = 12) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            a = await asyncio.to_thread(self.core.alerts.one,
                                        "SELECT * FROM alertas WHERE sid=? AND fecha_ingesta_utc>=? AND estado!='pendiente' "
                                        "ORDER BY fecha_ingesta_utc LIMIT 1", (sid, desde))
            if a:
                return a
            await asyncio.sleep(0.2)
        raise DemoError(f"No se registró la alerta SID {sid} en {timeout:.0f} s")

    # ------------------------------------------------------------- pasos
    async def _s_estado(self):
        svc = await self.core.services_local()
        need = ["centinela-ovs", "centinela-controller", "centinela-suricata", "centinela-alerts"]
        caidos = [s for s in need if svc.get(s) != "active"]
        health = await self.core.ctl("/health") or {}
        agentes = {d["nombre"]: (await self.core.agent(d, "/v1/metricas"))[0] == 200
                   for d in self.core.cfg.devices if d.get("agente")}
        q = (await self.core.ctl("/v1/quarantines") or {}).get("active", [])
        datos = {"servicios": svc, "switch_conectado": health.get("switch_connected"), "agentes": agentes,
                 "cuarentenas_activas": len(q)}
        if caidos or not health.get("switch_connected") or not all(agentes.values()):
            return False, f"Componentes no disponibles: {', '.join(caidos) or 'switch/agentes'}", datos
        if q and self.current["escenario"] in ("cuarentena", "completa"):
            return False, "Hay una cuarentena activa", datos
        return True, "Servicios activos, switch conectado al controlador y agentes disponibles", datos

    async def _s_portal(self):
        _, c = await self._probe()
        return c == 200, f"Respuesta HTTP {c} desde Lab-Cliente por la red experimental", {"codigo": c}

    async def _evento(self, tipo: str, sid: int, esperado: str):
        desde = utc_iso()
        r = await self._marker(tipo)
        a = await self._alert(sid, desde)
        _, c = await self._probe()
        ok = a["estado"] == esperado and c == 200
        return ok, (f"SID {sid} detectado · {a['severidad']} · estado «{a['estado']}» · {a['resultado']} · "
                    f"portal sigue disponible (HTTP {c})"), {
            "alerta_id": a["id"], "marcador_http": r.get("codigo"), "deteccion_ms": a["latencia_deteccion_ms"],
            "procesamiento_ms": a["tiempo_procesamiento_ms"], "portal": c}

    async def _s_info(self):
        return await self._evento("info", 9100001, "registrada")

    async def _s_advertencia(self):
        return await self._evento("advertencia", 9100002, "en_revision")

    async def _s_marcador(self):
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        await asyncio.sleep(0.8)                          # línea base del monitor antes del evento
        self._t_orden = time.time()
        self._desde = utc_iso(self._t_orden)
        r = await self._marker("cuarentena")
        return r.get("codigo") == 200, f"Lab-Cliente envió el marcador benigno (HTTP {r.get('codigo')})", {
            "orden_utc": self._desde}

    async def _s_deteccion(self):
        self._a = await self._alert(9100003, self._desde)
        a = self._a
        return True, f"Suricata detectó «{a['descripcion']}» desde {a['ip_origen']} ({a['mac_origen']})", {
            "alerta_id": a["id"], "deteccion_ms": a["latencia_deteccion_ms"], "ruta": a["http_ruta"]}

    async def _s_politica(self):
        a = self._a
        ok = a["estado"] == "mitigada"
        return ok, f"Política «{a['politica']}» → {a['resultado']}", {
            "procesamiento_ms": a["tiempo_procesamiento_ms"], "evento_a_politica_ms": a["latencia_politica_ms"]}

    async def _s_aplicacion(self):
        q = await self.core.ctl("/v1/quarantines") or {}
        act = next((x for x in q.get("active", []) + q.get("history", [])
                    if x.get("alert_id") == self._a["id"]), None)
        if not act:
            raise DemoError("El controlador no registra la cuarentena de esta alerta")
        self.q_started = act
        ok = act.get("extra", {}).get("barrier_confirmed") is True
        return ok, (f"lab-cliente aislado {act['duration_s']} s · 2 flujos DROP prioridad 200 confirmados por "
                    f"barrera OpenFlow en {act['apply_ms']} ms"), {
            "cuarentena_id": act["id"], "duracion_s": act["duration_s"], "expira_utc": act["expires_utc"],
            "aplicada_utc": act["extra"].get("applied_utc"), "apply_ms": act["apply_ms"]}

    async def _s_aislamiento(self):
        end = time.time() + 5
        while time.time() < end and self._monitor_result()[0] is None:
            await asyncio.sleep(0.1)
        ff, _ = self._monitor_result()
        admin = (await self.core.agent(self.cliente(), "/v1/metricas"))[0] == 200
        try:
            r = await self.core.http.get("http://10.10.0.10/api/health", timeout=3)
            victima = r.status_code
        except Exception:  # noqa: BLE001
            victima = 0
        ok = ff is not None and admin and victima == 200
        return ok, (f"El portal deja de responder desde Lab-Cliente · administración (SSH/gestión) disponible: "
                    f"{'sí' if admin else 'no'} · Víctima sigue sirviendo al resto (HTTP {victima})"), {
            "primera_falla_utc": utc_iso(ff) if ff else None, "admin": admin, "victima": victima}

    async def _s_cuenta(self):
        qid = self.q_started["id"]
        end = time.time() + self.q_started["duration_s"] + 30
        while time.time() < end:
            q = await self.core.ctl("/v1/quarantines") or {}
            h = next((x for x in q.get("history", []) if x["id"] == qid), None)
            if h and h.get("ended_utc"):
                self.q_end = h
                return True, f"La política finalizó ({h['end_reason']})", {"fin_utc": h["ended_utc"]}
            await asyncio.sleep(0.5)
        raise DemoError("La cuarentena no finalizó en el tiempo esperado")

    async def _s_recuperacion(self):
        end = time.time() + 30
        while time.time() < end and self._monitor_result()[1] is None:
            await asyncio.sleep(0.1)
        ff, fo = self._monitor_result()
        if fo is None:
            raise DemoError("El portal no volvió a responder desde Lab-Cliente")
        fin = parse_iso(self.q_end["ended_utc"]).timestamp()
        return True, f"Conectividad restaurada automáticamente {max(0, (fo - fin) * 1000):.0f} ms después del fin de la política", {
            "recuperado_utc": utc_iso(fo)}

    async def _s_resultado(self):
        t = {}
        if getattr(self, "_a", None) and self.q_started:
            a, q = self._a, self.q_end if hasattr(self, "q_end") else self.q_started
            ap = parse_iso(self.q_started["extra"]["applied_utc"]).timestamp()
            ff, fo = self._monitor_result()
            fin = parse_iso(q["ended_utc"]).timestamp() if q.get("ended_utc") else None
            t = {"deteccion_ms": a["latencia_deteccion_ms"], "procesamiento_ms": a["tiempo_procesamiento_ms"],
                 "evento_a_politica_ms": a["latencia_politica_ms"], "aplicacion_openflow_ms": self.q_started["apply_ms"],
                 "orden_a_politica_ms": round((ap - self._t_orden) * 1000, 1),
                 "duracion_configurada_s": self.q_started["duration_s"],
                 "duracion_efectiva_politica_ms": round((fin - ap) * 1000, 1) if fin else None,
                 "interrupcion_efectiva_ms": round((fo - ff) * 1000, 1) if ff and fo else None,
                 "recuperacion_efectiva_ms": round(max(0.0, fo - fin) * 1000, 1) if fo and fin else None,
                 "sondeos_monitor": len(self.monitor),
                 "nota": "Mediciones del monitor independiente; no dependen del ritmo de la presentación"}
        self.current["tiempos"] = t
        fallidos = [p["titulo"] for p in self.current["pasos"] if p["estado"] == "fallo"]
        ok = not fallidos
        superados = sum(p["estado"] == "ok" for p in self.current["pasos"]) + (1 if ok else 0)
        return ok, (f"{superados}/{len(self.current['pasos'])} pasos confirmados" if ok
                    else f"Fallaron: {', '.join(fallidos)}"), t
