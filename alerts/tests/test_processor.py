"""Pruebas unitarias del procesador de alertas (sin Suricata ni controlador reales).

Ejecutar: .venv-controller/bin/python -m pytest alerts/tests -q
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from centinela_alerts.config import AlertsConfig  # noqa: E402
from centinela_alerts.eve import EveTailer  # noqa: E402
from centinela_alerts.normalize import InvalidEvent, normalize_alert  # noqa: E402
from centinela_alerts.processor import Processor  # noqa: E402
from centinela_alerts.store import Store  # noqa: E402

REPO_CFG = Path(__file__).resolve().parents[1] / "config" / "alerts.yaml"
CLI_MAC = "52:54:00:ce:02:1e"


def ts(delta_s: float = 0) -> str:
    t = datetime.now(timezone.utc).astimezone() + timedelta(seconds=delta_s)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f%z")


def alert(sid=9100001, src="10.10.0.20", mac=CLI_MAC, when=0, sev=3, sig=None, extra=None):
    ev = {"timestamp": ts(when), "flow_id": 123456, "event_type": "alert", "src_ip": src, "src_port": 40000,
          "dest_ip": "10.10.0.10", "dest_port": 80, "proto": "TCP", "app_proto": "http",
          "ether": {"src_mac": mac, "dest_mac": "52:54:00:ce:01:14"},
          "alert": {"action": "allowed", "gid": 1, "signature_id": sid, "rev": 1,
                    "signature": sig or f"regla {sid}", "category": "Misc activity", "severity": sev},
          "http": {"hostname": "10.10.0.10", "url": f"/centinela-demo/x?token=SECRETO&u=1"}}
    ev.update(extra or {})
    return (json.dumps(ev) + "\n").encode()


class FakeController:
    def __init__(self, code=201):
        self.code, self.calls = code, []

    def quarantine(self, **body):
        self.calls.append(body)
        if self.code != 201:
            return self.code, {"error": "simulado"}
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        return 201, {"quarantine": {"id": "q1", "duration_s": body["duration_s"], "apply_ms": 1.5,
                                    "extra": {"applied_utc": now}}}

    def health(self):
        return 200, {"status": "ok"}

    def quarantines(self):
        return 200, {"active": [], "history": [], "counters": {}}


@pytest.fixture
def env(tmp_path):
    cfg = AlertsConfig.load(str(REPO_CFG))
    cfg.eve_file = str(tmp_path / "eve.json")
    cfg.database = str(tmp_path / "db" / "seg.db")
    cfg.status_file = str(tmp_path / "db" / "estado.json")
    Path(cfg.eve_file).write_bytes(b"")
    return cfg


def make(cfg, ctl=None):
    return Processor(cfg, client=ctl or FakeController())


def append(cfg, data: bytes):
    with open(cfg.eve_file, "ab") as fh:
        fh.write(data)


def rows(p):
    return p.store.recent(100)


# ------------------------------------------------------------- normalización
def test_normaliza_y_clasifica_reglas_locales():
    cfg = AlertsConfig.load(str(REPO_CFG))
    for sid, pol, sev in [(9100001, "informativa", "baja"), (9100002, "advertencia", "media"),
                          (9100003, "cuarentena", "alta")]:
        a = normalize_alert(json.loads(alert(sid)), cfg.rules)
        assert (a.politica, a.severidad) == (pol, sev)
        assert a.event_ts.tzinfo == timezone.utc
        assert a.http_path == "/centinela-demo/x"          # sin parámetros (privacidad)
    et = normalize_alert(json.loads(alert(2001219, sev=1)), cfg.rules)
    assert (et.politica, et.severidad) == ("observacion", "alta")


@pytest.mark.parametrize("bad", [
    {"event_type": "alert"},
    {"event_type": "alert", "alert": {"signature_id": "x"}},
    {"event_type": "alert", "timestamp": "ayer", "src_ip": "10.10.0.20", "dest_ip": "10.10.0.10",
     "alert": {"signature_id": 1, "signature": "s"}},
    {"event_type": "alert", "timestamp": ts(), "src_ip": "no-ip", "dest_ip": "10.10.0.10",
     "alert": {"signature_id": 1, "signature": "s"}},
])
def test_eventos_invalidos(bad):
    with pytest.raises(InvalidEvent):
        normalize_alert(bad, {})


# ------------------------------------------------------------------- lector
def test_json_valido_invalido_e_incompleto(env):
    p = make(env)
    append(env, alert(9100001) + b"{esto no es json}\n" + alert(9100002)[:40])   # última incompleta
    p.run_once()
    assert p.stats["alertas_nuevas"] == 1 and p.stats["json_invalido"] == 1
    assert p.tailer.stats["incompletas_en_espera"] >= 1
    append(env, alert(9100002)[40:])                    # se completa la línea
    p.run_once()
    assert p.stats["alertas_nuevas"] == 2
    estados = {r["sid"]: r["estado"] for r in rows(p)}
    assert estados == {9100001: "registrada", 9100002: "en_revision"}


def test_duplicados_no_se_registran_ni_actuan(env):
    ctl = FakeController()
    p = make(env, ctl)
    line = alert(9100003)
    append(env, line + line)
    p.run_once()
    assert p.stats["alertas_nuevas"] == 1 and p.stats["duplicadas"] == 1 and len(ctl.calls) == 1


def test_rotacion_de_registros(env):
    p = make(env)
    append(env, alert(9100001, when=-1))
    p.run_once()
    append(env, alert(9100002, when=-0.5))                  # escrita justo antes de rotar
    os.rename(env.eve_file, env.eve_file + ".1")
    Path(env.eve_file).write_bytes(alert(9100001, when=0, sig="tras rotar"))
    for _ in range(3):
        p.run_once()
    assert p.stats["alertas_nuevas"] == 3 and p.tailer.stats["rotaciones"] == 1


def test_truncado(env):
    p = make(env)
    append(env, alert(9100001) + alert(9100001, sig="b"))
    p.run_once()
    Path(env.eve_file).write_bytes(alert(9100001, sig="c"))   # copytruncate
    p.run_once(); p.run_once()
    assert p.stats["alertas_nuevas"] == 3 and p.tailer.stats["truncados"] == 1


def test_reinicio_reanuda_sin_duplicar(env):
    p = make(env)
    append(env, alert(9100001) + alert(9100002))
    p.run_once()
    p.tailer.close()
    p2 = make(env)                                       # "reinicio" del procesador
    append(env, alert(9100001, sig="nueva"))
    p2.run_once()
    assert p2.stats["alertas_nuevas"] == 1 and len(rows(p2)) == 3


def test_reinicio_con_fichero_rotado_mientras_estaba_parado(env):
    p = make(env)
    append(env, alert(9100001))
    p.run_once()
    p.tailer.close()
    append(env, alert(9100002, sig="sin leer antes de rotar"))
    os.rename(env.eve_file, env.eve_file + ".1")
    Path(env.eve_file).write_bytes(alert(9100001, sig="nuevo fichero"))
    p2 = make(env)
    for _ in range(3):
        p2.run_once()
    assert p2.tailer.stats["reanudado_desde_rotado"] == 1 and len(rows(p2)) == 3


# ------------------------------------------------------- políticas de acción
def test_cuarentena_autorizada(env):
    ctl = FakeController()
    p = make(env, ctl)
    append(env, alert(9100003))
    p.run_once()
    r = rows(p)[0]
    assert r["estado"] == "mitigada" and r["accion"] == "cuarentena" and r["accion_duracion_s"] == 30
    assert ctl.calls[0]["target"] == "lab-cliente" and ctl.calls[0]["observed_mac"] == CLI_MAC
    assert r["latencia_politica_ms"] is not None and r["tiempo_procesamiento_ms"] is not None


@pytest.mark.parametrize("kw,motivo", [
    ({"src": "10.10.0.10", "mac": "52:54:00:ce:01:14"}, "fuera del inventario"),   # víctima
    ({"src": "192.168.150.1", "mac": "52:54:00:29:c6:40"}, "fuera del inventario"),  # anfitrión
    ({"mac": "52:54:00:aa:bb:cc"}, "identidad no verificada"),                        # IP suplantada
    ({"when": -600}, "evento antiguo"),                                               # relectura
])
def test_cuarentena_rechazada_sin_llamar_al_controlador(env, kw, motivo):
    ctl = FakeController()
    p = make(env, ctl)
    append(env, alert(9100003, **kw))
    p.run_once()
    r = rows(p)[0]
    assert motivo in r["resultado"] and ctl.calls == []


def test_reglas_generales_nunca_aislan(env):
    ctl = FakeController()
    p = make(env, ctl)
    append(env, alert(2010935, sev=1))
    p.run_once()
    assert rows(p)[0]["estado"] == "observada" and ctl.calls == []


@pytest.mark.parametrize("code,estado", [(409, "agrupada"), (403, "rechazada"), (0, "error")])
def test_respuestas_del_controlador(env, code, estado):
    p = make(env, FakeController(code))
    append(env, alert(9100003))
    p.run_once()
    assert rows(p)[0]["estado"] == estado


def test_recuperacion_de_pendientes(env):
    ctl = FakeController()
    p = make(env, ctl)
    a = normalize_alert(json.loads(alert(9100003)), p.cfg.rules)
    p.store.insert_alert(a, "huella-x", datetime.now(timezone.utc).isoformat(), 1.0, env.eve_file, 1, 0)
    assert p.recover_pending() == 1 and rows(p)[0]["estado"] == "mitigada"


def test_estado_y_metricas(env):
    p = make(env)
    append(env, alert(9100001) + alert(9100002) + alert(9100003))
    p.run_once()
    p.write_status()
    st = json.loads(Path(env.status_file).read_text())
    assert st["eventos"]["total"] == 3
    assert st["eventos"]["por_severidad"] == {"alta": 1, "baja": 1, "media": 1}
    assert st["eventos"]["marcados_revision"] == 1
    assert st["tiempos_ms"]["evento_a_politica_aplicada"]["n"] == 1


def test_configuracion_rechaza_cuarentena_no_autorizada(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text("rules:\n  1: {politica: cuarentena, severidad: alta, categoria: x}\n")
    with pytest.raises(ValueError):
        AlertsConfig.load(str(p))
    p.write_text("quarantine_duration_s: 45\n")
    with pytest.raises(ValueError):
        AlertsConfig.load(str(p))
