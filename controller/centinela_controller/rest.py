"""API de estado de solo lectura (WSGI mínimo sobre os_ken.lib.hub, sin dependencias extra).

Escucha por defecto en 127.0.0.1:8080: solo es accesible desde la propia Lab-Centinela
(la futura API REST de la fase 9 la consultará localmente).

  GET /health            → {"status":"ok", ...}
  GET /v1/status         → resumen del controlador y switches
  GET /v1/switches       → switches conectados/desconectados
  GET /v1/macs           → tabla de aprendizaje MAC
  GET /v1/flows          → flujos (última consulta de estadísticas)
  GET /v1/ports          → contadores por puerto
  GET /v1/events?limit=N → últimos eventos
  GET /v1/quarantines    → cuarentenas activas, historial, contadores y configuración
  POST /v1/quarantines          {target, duration_s?, reason?, alert_id?, observed_ip?, observed_mac?}
  POST /v1/quarantines/release  {target, reason?}
     Los POST exigen la cabecera X-Centinela-Token (fichero /etc/centinela/controller-api.token).
"""
from __future__ import annotations

import hmac
import json
from urllib.parse import parse_qs

from .state import NetworkState


MAX_BODY = 4096


def make_wsgi_app(state: NetworkState, ops=None, token: str | None = None):
    """ops: objeto con quarantine_snapshot(), quarantine_start(dict), quarantine_release(dict)
    que devuelven (código_http, dict). token: secreto exigido en los POST."""
    def respond(start_response, status: str, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        start_response(status, [("Content-Type", "application/json; charset=utf-8"),
                                ("Content-Length", str(len(raw))),
                                ("Cache-Control", "no-store")])
        return [raw]

    def post(environ, start_response, path):
        if ops is None or not token:
            return respond(start_response, "405 Method Not Allowed", {"error": "operación no disponible"})
        given = environ.get("HTTP_X_CENTINELA_TOKEN", "")
        if not hmac.compare_digest(given.encode(), token.encode()):
            return respond(start_response, "401 Unauthorized", {"error": "token inválido"})
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            return respond(start_response, "400 Bad Request", {"error": "cuerpo JSON requerido (≤4 KiB)"})
        try:
            body = json.loads(environ["wsgi.input"].read(length))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return respond(start_response, "400 Bad Request", {"error": "JSON inválido"})
        if path == "/v1/quarantines":
            code, data = ops.quarantine_start(body)
        elif path == "/v1/quarantines/release":
            code, data = ops.quarantine_release(body)
        else:
            return respond(start_response, "404 Not Found", {"error": "ruta no encontrada"})
        reasons = {200: "OK", 201: "Created", 400: "Bad Request", 403: "Forbidden",
                   404: "Not Found", 409: "Conflict", 422: "Unprocessable Entity",
                   503: "Service Unavailable"}
        return respond(start_response, f"{code} {reasons.get(code, 'Error')}", data)

    def app(environ, start_response):
        path = environ.get("PATH_INFO", "/").rstrip("/") or "/"
        method = environ.get("REQUEST_METHOD")
        if method == "POST":
            return post(environ, start_response, path)
        if method != "GET":
            return respond(start_response, "405 Method Not Allowed", {"error": "método no permitido"})
        if path == "/v1/quarantines":
            if ops is None:
                return respond(start_response, "404 Not Found", {"error": "cuarentenas no disponibles"})
            return respond(start_response, "200 OK", ops.quarantine_snapshot())
        snap = state.snapshot()
        if path == "/health":
            ok = any(s["connected"] for s in snap["switches"])
            return respond(start_response, "200 OK",
                           {"status": "ok", "switch_connected": ok,
                            "uptime_s": snap["controller"]["uptime_s"]})
        if path == "/v1/status":
            return respond(start_response, "200 OK",
                           {"controller": snap["controller"], "switches": snap["switches"],
                            "mac_count": sum(len(t) for t in snap["mac_table"].values()),
                            "flow_count": sum(len(f) for f in snap["flows"].values())})
        if path == "/v1/switches":
            return respond(start_response, "200 OK", {"switches": snap["switches"]})
        if path == "/v1/macs":
            return respond(start_response, "200 OK", {"mac_table": snap["mac_table"]})
        if path == "/v1/flows":
            return respond(start_response, "200 OK", {"flows": snap["flows"]})
        if path == "/v1/ports":
            return respond(start_response, "200 OK", {"ports": snap["ports"]})
        if path == "/v1/events":
            qs = parse_qs(environ.get("QUERY_STRING", ""))
            try:
                limit = max(1, min(500, int(qs.get("limit", ["50"])[0])))
            except ValueError:
                return respond(start_response, "400 Bad Request", {"error": "limit inválido"})
            return respond(start_response, "200 OK", {"events": list(state.events)[-limit:]})
        return respond(start_response, "404 Not Found", {"error": "ruta no encontrada"})

    return app
