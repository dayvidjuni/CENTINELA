"""Pruebas unitarias de la API de CENTINELA (lógica pura, sin servicios).

Ejecutar: .venv-api/bin/python -m pytest backend/tests -q
"""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException  # noqa: E402

from centinela_api.auth import Limiter, hash_password, token_hash, verify_password  # noqa: E402
from centinela_api.config import Settings  # noqa: E402
from centinela_api.core import RateTracker, port_key  # noqa: E402
from centinela_api.db import Database  # noqa: E402
from centinela_api.demo import ESCENARIOS, PAUSABLES  # noqa: E402
from centinela_api.routes import _alert_where, _csv, _flow_tipo  # noqa: E402

CFG = Path(__file__).resolve().parents[1] / "config" / "api.yaml"


def test_configuracion_e_inventario_real():
    s = Settings.load(str(CFG))
    assert [d["nombre"] for d in s.devices] == ["lab-centinela", "lab-victima", "lab-cliente"]
    assert s.listen_host == "127.0.0.1" and s.listen_port == 8090
    assert s.device_by_ip("10.10.0.20")["nombre"] == "lab-cliente"


def test_tasas_sin_valores_negativos_ni_reinicios():
    r = RateTracker()
    assert r.rate("x", 100, 10.0) is None            # primera lectura: aún no hay tasa
    assert r.rate("x", 150, 15.0) == 10.0             # 50 en 5 s
    assert r.rate("x", 20, 20.0) is None              # contador reiniciado → se descarta
    assert r.rate("x", 70, 25.0) == 10.0
    assert r.rate("x", 70, 25.0) is None              # mismo instante → sin división por cero
    assert r.rate("y", None, 1.0) is None
    assert port_key(4294967294) == "LOCAL" and port_key(2) == "2"


def test_contrasenas_y_tokens():
    h = hash_password("prueba segura")
    assert verify_password("prueba segura", h) and not verify_password("otra", h)
    assert not verify_password("x", "basura")
    assert len(token_hash("abc")) == 64


def test_limitador_de_intentos():
    lim = Limiter(3, 60)
    for _ in range(3):
        assert not lim.blocked("k")
        lim.fail("k")
    assert lim.blocked("k")
    lim.clear("k")
    assert not lim.blocked("k")


def _core():
    return SimpleNamespace(cfg=Settings.load(str(CFG)))


def test_filtros_de_alertas_parametrizados():
    where, args, filtros = _alert_where(_core(), "x' OR 1=1 --", "alta,media,bogus", None, None,
                                        "lab-cliente", "demostracion", None)
    assert "x' OR 1=1" not in where                    # el texto va como parámetro, nunca en el SQL
    assert args.count("%x' OR 1=1 --%") == 5
    assert filtros["severidad"] == ["alta", "media"]  # valores desconocidos se ignoran
    assert "10.10.0.20" in args
    with pytest.raises(HTTPException):
        _alert_where(_core(), None, None, "no-es-fecha", None, None, "todas", None)
    with pytest.raises(HTTPException):
        _alert_where(_core(), None, None, None, None, "equipo-falso", "todas", None)


def test_csv_con_metadatos():
    out = _csv([{"a": 1, "b": {"x": 2}}], {"reporte": "prueba", "unidades": "ms"})
    lines = out.splitlines()
    assert lines[0] == "# reporte: prueba" and lines[1] == "# unidades: ms"
    assert lines[2] == "a,b" and '"{""x"": 2}"' in lines[3]


def test_clasificacion_de_flujos():
    assert _flow_tipo({"cookie": "0xce4711", "priority": 200}) == "cuarentena"
    assert _flow_tipo({"cookie": "0xce4710", "priority": 0}) == "table-miss"
    assert _flow_tipo({"cookie": "0xce4710", "priority": 10}) == "reenvío aprendido"


def test_escenarios_cerrados_y_pausas_solo_antes_de_actuar():
    assert set(ESCENARIOS) == {"estado", "info", "advertencia", "cuarentena", "completa"}
    # Ningún paso posterior al marcador (detección, política, aplicación, cuenta, recuperación) se pausa
    assert not PAUSABLES & {"deteccion", "politica", "aplicacion", "aislamiento", "cuenta", "recuperacion"}


def test_retencion_de_metricas(tmp_path):
    db = Database(str(tmp_path / "a.db"))
    now = int(time.time())
    db.executemany("INSERT INTO metricas VALUES (?,?,?)", [(now - 50 * 3600, "s", 1.0), (now, "s", 2.0)])
    r = db.retention(48, 90)
    assert r["metricas_borradas"] == 1
    assert db.one("SELECT COUNT(*) n FROM metricas")["n"] == 1
