"""API del Portal Académico (FastAPI). Nginx sirve la interfaz estática y reenvía /api/.

Rutas:
  GET  /api/health      disponibilidad del servicio (pública)
  POST /api/login       inicio de sesión → cookie HttpOnly
  POST /api/logout      cierre de sesión
  GET  /api/me          perfil del estudiante
  GET  /api/dashboard   resumen para el panel
  GET  /api/courses     cursos matriculados
  GET  /api/grades      calificaciones por curso
  GET  /api/schedule    horario semanal
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi.exceptions import RequestValidationError
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.orm import Session as DBSession, selectinload, sessionmaker

from . import __version__
from .config import load_settings
from .models import Course, Enrollment, Grade, Session, Student, User
from .security import DUMMY_HASH, new_session_token, token_hash, verify_password

log = logging.getLogger("portal")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

settings = load_settings()
engine = create_engine(settings.db_url, pool_pre_ping=True, pool_recycle=1800, pool_size=5)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
STARTED = time.monotonic()
COOKIE = "portal_session"
PERIODO_ACTUAL = "2026-II"
DIAS = {1: "Lunes", 2: "Martes", 3: "Miércoles", 4: "Jueves", 5: "Viernes", 6: "Sábado"}

app = FastAPI(title="Portal Académico — Universidad de Pinoalto", version=__version__,
              docs_url=None, redoc_url=None, openapi_url=None)


# ------------------------------------------------------------------ utilidades
def get_db():
    with SessionLocal() as db:
        yield db


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def client_ip(request: Request) -> str:
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "-")


def require_ajax(x_requested_with: Annotated[str | None, Header()] = None):
    """Protección CSRF adicional a SameSite=Strict: las peticiones que cambian estado
    deben llevar una cabecera que un formulario de otro sitio no puede añadir."""
    if x_requested_with != "portal":
        raise HTTPException(status_code=403, detail="Solicitud no permitida")


class Failures:
    """Limitador de intentos fallidos de inicio de sesión (por usuario e IP)."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def _prune(self, key: str):
        q, limit = self.hits[key], time.monotonic() - settings.login_window_seconds
        while q and q[0] < limit:
            q.popleft()

    def blocked(self, key: str) -> bool:
        self._prune(key)
        return len(self.hits[key]) >= settings.login_max_failures

    def add(self, key: str):
        self.hits[key].append(time.monotonic())

    def clear(self, key: str):
        self.hits.pop(key, None)


failures = Failures()


def current_user(request: Request, db: Annotated[DBSession, Depends(get_db)],
                 portal_session: Annotated[str | None, Cookie()] = None) -> User:
    if not portal_session or len(portal_session) > 100:
        raise HTTPException(status_code=401, detail="Sesión no iniciada")
    s = db.scalar(select(Session).where(Session.token_hash == token_hash(portal_session))
                  .options(selectinload(Session.user).selectinload(User.student)))
    t = now()
    idle_limit = t - timedelta(minutes=settings.session_idle_minutes)
    if s is None or s.expira_en <= t or s.ultimo_uso <= idle_limit or not s.user.activo:
        if s is not None:
            db.delete(s)
            db.commit()
        raise HTTPException(status_code=401, detail="Sesión expirada")
    s.ultimo_uso = t
    db.commit()
    request.state.user = s.user
    return s.user


def student_of(user: User) -> Student:
    if user.student is None:
        raise HTTPException(status_code=403, detail="El usuario no es estudiante")
    return user.student


def q2(v) -> float | None:
    return None if v is None else float(Decimal(v).quantize(Decimal("0.01"), ROUND_HALF_UP))


def course_average(grades: list[Grade]) -> dict:
    """Promedio ponderado de las evaluaciones ya calificadas."""
    done = [g for g in grades if g.nota is not None]
    w = sum((g.peso for g in done), Decimal(0))
    avg = sum((g.nota * g.peso for g in done), Decimal(0)) / w if w else None
    return {"promedio": q2(avg), "avance": q2(w), "aprobado": None if avg is None else avg >= Decimal("10.5")}


def enrollments_of(db: DBSession, student: Student) -> list[Enrollment]:
    return list(db.scalars(
        select(Enrollment).where(Enrollment.estudiante_id == student.id,
                                 Enrollment.periodo == PERIODO_ACTUAL)
        .options(selectinload(Enrollment.course).selectinload(Course.schedules),
                 selectinload(Enrollment.grades))
        .order_by(Enrollment.id)))


def schedule_items(enrs: list[Enrollment]) -> list[dict]:
    items = [{"dia": s.dia, "dia_nombre": DIAS[s.dia], "inicio": s.hora_inicio.strftime("%H:%M"),
              "fin": s.hora_fin.strftime("%H:%M"), "aula": s.aula, "tipo": s.tipo,
              "curso": e.course.nombre, "codigo": e.course.codigo, "color": e.course.color}
             for e in enrs for s in e.course.schedules]
    return sorted(items, key=lambda i: (i["dia"], i["inicio"]))


# --------------------------------------------------------------------- rutas
@app.get("/api/health")
def health(response: Response):
    response.headers["Cache-Control"] = "no-store"
    db_ok, latency = False, None
    t0 = time.perf_counter()
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        db_ok, latency = True, round((time.perf_counter() - t0) * 1000, 1)
    except Exception as exc:  # noqa: BLE001 — se informa sin detalles internos
        log.warning("health: base de datos no disponible (%s)", exc.__class__.__name__)
    body = {"status": "ok" if db_ok else "degradado", "servicio": "Portal Académico",
            "version": __version__, "base_datos": "ok" if db_ok else "error",
            "latencia_db_ms": latency, "uptime_s": int(time.monotonic() - STARTED),
            "hora_servidor": now().isoformat()}
    return JSONResponse(body, status_code=200 if db_ok else 503)


class LoginIn(BaseModel):
    usuario: str = Field(min_length=3, max_length=50, pattern=r"^[a-z0-9._-]+$")
    password: str = Field(min_length=1, max_length=128)


@app.post("/api/login", dependencies=[Depends(require_ajax)])
def login(data: LoginIn, request: Request, response: Response,
          db: Annotated[DBSession, Depends(get_db)]):
    ip = client_ip(request)
    key = f"{data.usuario}|{ip}"
    if failures.blocked(key):
        log.warning("login bloqueado temporalmente usuario=%s ip=%s", data.usuario, ip)
        raise HTTPException(status_code=429, detail="Demasiados intentos. Espere unos minutos.")
    user = db.scalar(select(User).where(User.usuario == data.usuario))
    valid = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if not (user and valid and user.activo):
        failures.add(key)
        log.info("login fallido usuario=%s ip=%s", data.usuario, ip)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    failures.clear(key)
    token, th = new_session_token()
    t = now()
    db.execute(delete(Session).where(Session.expira_en <= t))      # limpieza de expiradas
    db.add(Session(token_hash=th, usuario_id=user.id, creada_en=t, ultimo_uso=t,
                   expira_en=t + timedelta(hours=settings.session_absolute_hours)))
    db.execute(update(User).where(User.id == user.id).values(ultimo_acceso=t))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/",
                        secure=settings.cookie_secure,
                        max_age=settings.session_absolute_hours * 3600)
    log.info("login correcto usuario=%s ip=%s", user.usuario, ip)
    return {"ok": True, "usuario": user.usuario}


@app.post("/api/logout", dependencies=[Depends(require_ajax)])
def logout(response: Response, db: Annotated[DBSession, Depends(get_db)],
           portal_session: Annotated[str | None, Cookie()] = None):
    if portal_session:
        db.execute(delete(Session).where(Session.token_hash == token_hash(portal_session)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def me(user: Annotated[User, Depends(current_user)]):
    s = student_of(user)
    return {"usuario": user.usuario, "rol": user.rol,
            "ultimo_acceso": user.ultimo_acceso.isoformat() if user.ultimo_acceso else None,
            "estudiante": {"codigo": s.codigo, "nombres": s.nombres, "apellidos": s.apellidos,
                           "correo": s.correo, "programa": s.programa, "ciclo": s.ciclo,
                           "anio_ingreso": s.anio_ingreso, "asesor": s.asesor}}


@app.get("/api/courses")
def courses(user: Annotated[User, Depends(current_user)],
            db: Annotated[DBSession, Depends(get_db)]):
    enrs = enrollments_of(db, student_of(user))
    return {"periodo": PERIODO_ACTUAL, "cursos": [{
        "codigo": e.course.codigo, "nombre": e.course.nombre, "creditos": e.course.creditos,
        "docente": e.course.docente, "departamento": e.course.departamento,
        "descripcion": e.course.descripcion, "color": e.course.color, "seccion": e.seccion,
        "estado": e.estado, **course_average(e.grades),
        "sesiones": [f"{DIAS[s.dia]} {s.hora_inicio:%H:%M}–{s.hora_fin:%H:%M} · {s.aula}"
                     for s in e.course.schedules]} for e in enrs]}


@app.get("/api/grades")
def grades(user: Annotated[User, Depends(current_user)],
           db: Annotated[DBSession, Depends(get_db)]):
    enrs = enrollments_of(db, student_of(user))
    return {"periodo": PERIODO_ACTUAL, "escala": "0-20 (aprobatoria 10.5)", "cursos": [{
        "codigo": e.course.codigo, "nombre": e.course.nombre, "creditos": e.course.creditos,
        "color": e.course.color, **course_average(e.grades),
        "evaluaciones": [{"evaluacion": g.evaluacion, "peso": q2(g.peso), "nota": q2(g.nota),
                          "fecha": g.fecha.isoformat() if g.fecha else None}
                         for g in e.grades]} for e in enrs]}


@app.get("/api/schedule")
def schedule(user: Annotated[User, Depends(current_user)],
             db: Annotated[DBSession, Depends(get_db)]):
    return {"periodo": PERIODO_ACTUAL, "dias": DIAS,
            "sesiones": schedule_items(enrollments_of(db, student_of(user)))}


@app.get("/api/dashboard")
def dashboard(user: Annotated[User, Depends(current_user)],
              db: Annotated[DBSession, Depends(get_db)]):
    s = student_of(user)
    enrs = enrollments_of(db, s)
    avgs = [(course_average(e.grades)["promedio"], e.course.creditos) for e in enrs]
    graded = [(a, c) for a, c in avgs if a is not None]
    ponderado = (sum(a * c for a, c in graded) / sum(c for _, c in graded)) if graded else None
    items = schedule_items(enrs)
    hoy = datetime.now().isoweekday()
    hora = datetime.now().strftime("%H:%M")
    proximas = [i for i in items if (i["dia"], i["inicio"]) >= (hoy, hora)] + items
    recientes = sorted(((g, e) for e in enrs for g in e.grades if g.fecha),
                       key=lambda x: x[0].fecha, reverse=True)[:5]
    return {"nombre": s.nombres, "periodo": PERIODO_ACTUAL, "cursos": len(enrs),
            "creditos": sum(e.course.creditos for e in enrs),
            "promedio_ponderado": q2(ponderado),
            "proxima_clase": proximas[0] if proximas else None,
            "notas_recientes": [{"curso": e.course.nombre, "evaluacion": g.evaluacion,
                                 "nota": q2(g.nota), "fecha": g.fecha.isoformat()}
                                for g, e in recientes]}


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code,
                        headers={"Cache-Control": "no-store"})


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    # Respuesta genérica: nunca se devuelve el contenido enviado (podría incluir la contraseña)
    campos = sorted({str(e.get("loc", ["", "?"])[-1]) for e in exc.errors()})
    return JSONResponse({"error": "Datos no válidos", "campos": campos}, status_code=422)
