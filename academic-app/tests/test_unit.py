"""Pruebas unitarias del Portal Académico (sin base de datos).

Ejecutar: .venv-api/bin/python -m pytest academic-app/tests -q
"""
import os
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PORTAL_DB_PASSWORD", "solo-para-pruebas")

from portal import security  # noqa: E402
from portal.models import Grade  # noqa: E402


def test_hash_y_verificacion():
    h = security.hash_password("Clave segura 123")
    assert h.startswith("scrypt$16384$8$1$")
    assert security.verify_password("Clave segura 123", h)
    assert not security.verify_password("otra", h)
    assert security.hash_password("x") != security.hash_password("x")   # sal aleatoria
    assert not security.verify_password("x", "formato-invalido")


def test_tokens_de_sesion():
    token, th = security.new_session_token()
    assert len(token) >= 40 and len(th) == 64
    assert security.token_hash(token) == th


def test_ddl_mysql():
    from portal.manage import cmd_schema_sql
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_schema_sql()
    ddl = buf.getvalue()
    for t in ("usuarios", "estudiantes", "cursos", "matriculas", "calificaciones", "horarios", "sesiones"):
        assert f"CREATE TABLE {t}" in ddl
    assert "ENGINE=InnoDB" in ddl and "FOREIGN KEY" in ddl


def test_promedio_ponderado():
    from portal.main import course_average
    g = [Grade(peso=Decimal("15"), nota=Decimal("14")), Grade(peso=Decimal("25"), nota=Decimal("10")),
         Grade(peso=Decimal("25"), nota=None)]
    r = course_average(g)
    assert r["promedio"] == 11.5 and r["avance"] == 40.0 and r["aprobado"] is True


def test_rutas_registradas():
    from portal.main import app
    paths = {r.path for r in app.routes}
    assert {"/api/health", "/api/login", "/api/logout", "/api/me", "/api/courses",
            "/api/grades", "/api/schedule", "/api/dashboard"} <= paths
