"""Aplicación FastAPI de CENTINELA: API REST /api/v1, WebSocket /api/v1/ws y dashboard estático.

Escucha SOLO en 127.0.0.1:8090 de Lab-Centinela. Desde el anfitrión se accede con un túnel SSH
administrativo por la red de gestión (scripts/dashboard.sh start), independiente de Lab-Cliente,
por lo que el panel sigue disponible durante una cuarentena.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from . import __version__
from .auth import COOKIE, token_hash
from .config import Settings
from .core import Core
from .demo import DemoRunner
from .routes import api

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # sin una línea por petición interna

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self' ws://127.0.0.1:8090 ws://localhost:8090; frame-ancestors 'none'; base-uri 'self'; "
       "form-action 'self'")


@asynccontextmanager
async def lifespan(app: FastAPI):
    c = Core(Settings.load())
    c.demo = DemoRunner(c)
    app.state.core = c
    c.start()
    yield
    await c.stop()


app = FastAPI(title="CENTINELA — API REST", version=__version__, lifespan=lifespan,
              description="Plataforma de seguridad y administración SDN del laboratorio CENTINELA. "
                          "Todas las rutas requieren sesión; las operaciones que cambian estado requieren rol "
                          "administrador y cabecera X-CSRF-Token.",
              docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(api)


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail, "codigo": exc.status_code}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    campos = sorted({".".join(str(x) for x in e.get("loc", [])[1:]) or "cuerpo" for e in exc.errors()})
    return JSONResponse({"error": "Datos no válidos", "codigo": 422, "campos": campos}, status_code=422)


@app.get("/api/v1/openapi.json", tags=["Documentación"], include_in_schema=False)
async def openapi(request: Request):
    from .auth import require_user
    require_user(request)
    return app.openapi()


@app.get("/api/salud", include_in_schema=False)
async def salud():
    return {"estado": "ok", "version": __version__}


@app.websocket("/api/v1/ws")
async def ws(websocket: WebSocket):
    c = websocket.app.state.core
    origin = websocket.headers.get("origin")
    tok = websocket.cookies.get(COOKIE)
    ses = c.db.one("SELECT * FROM sesiones WHERE token_hash=? AND expira>?", (token_hash(tok), __import__("time").time())) if tok else None
    if (origin and origin not in c.cfg.allowed_origins) or not ses:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    c.ws_clients.add(websocket)
    try:
        if c.live:
            import json
            await websocket.send_text(json.dumps(c.live, default=str))
        while True:
            msg = await websocket.receive_text()        # ping del cliente para mantener viva la conexión
            if msg == "ping":
                await websocket.send_text('{"tipo":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        c.ws_clients.discard(websocket)


# ------------------------------------------------------------------ dashboard
STATIC = os.environ.get("CENTINELA_DASHBOARD_DIR", "/opt/centinela/dashboard")
if os.path.isdir(os.path.join(STATIC, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC, "assets")), name="assets")


@app.get("/{ruta:path}", include_in_schema=False)
async def spa(ruta: str):
    if ruta.startswith("api/"):
        raise HTTPException(404, "Ruta no encontrada")
    f = os.path.join(STATIC, ruta)
    if ruta and os.path.isfile(f) and os.path.realpath(f).startswith(os.path.realpath(STATIC)):
        return FileResponse(f)
    idx = os.path.join(STATIC, "index.html")
    if os.path.isfile(idx):
        return FileResponse(idx, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"error": "Dashboard no desplegado"}, status_code=503)
