"""Pruebas unitarias del gestor de cuarentenas y de la API local (sin switch real)."""
import io
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from centinela_controller.config import ControllerConfig  # noqa: E402
from centinela_controller.policy import Action, AllowAllPolicy, QuarantineAwarePolicy  # noqa: E402
from centinela_controller.quarantine import (QuarantineError, QuarantineManager,  # noqa: E402
                                             utcnow)
from centinela_controller.rest import make_wsgi_app  # noqa: E402
from centinela_controller.state import NetworkState  # noqa: E402

REPO_CFG = Path(__file__).resolve().parents[1] / "config" / "controller.yaml"
CLI_MAC = "52:54:00:ce:02:1e"
VIC_MAC = "52:54:00:ce:01:14"
LEARNED = {CLI_MAC: 2, VIC_MAC: 1}


def mgr(tmp_path=None):
    cfg = ControllerConfig.load(str(REPO_CFG))
    q = cfg.quarantine
    return QuarantineManager(cfg.inventory, q["allowed_durations"], q["default_duration"],
                             q["max_duration"], str(tmp_path / "q.json") if tmp_path else None)


def learned(mac):
    return LEARNED.get(mac)


def test_configuracion_del_repositorio():
    m = mgr()
    assert m.default_duration == 30 and m.allowed == [15, 30, 60, 120] and m.max_duration == 120
    assert [h.name for h in m.hosts.values() if h.quarantinable] == ["lab-cliente"]


def test_cuarentena_del_cliente_por_nombre_e_ip():
    m = mgr()
    q = m.start("lab-cliente", 30, learned, observed_ip="10.10.0.20", observed_mac=CLI_MAC)
    assert q.port == 2 and q.mac == CLI_MAC and 29 < q.remaining_s() <= 30
    m.release("10.10.0.20")
    q2 = m.start("10.10.0.20", 15, learned)
    assert q2.target == "lab-cliente"


@pytest.mark.parametrize("target", ["lab-victima", "lab-centinela", "10.10.0.10", "10.10.0.1",
                                    "192.168.150.30", "192.168.150.1", "desconocido"])
def test_nunca_aisla_equipos_protegidos_ni_externos(target):
    m = mgr()
    with pytest.raises(QuarantineError) as e:
        m.start(target, 30, learned)
    assert e.value.status == 403
    assert not m.active


@pytest.mark.parametrize("dur", [0, 5, 45, 121, 600, -30])
def test_duraciones_no_permitidas(dur):
    with pytest.raises(QuarantineError) as e:
        mgr().start("lab-cliente", dur, learned)
    assert e.value.status == 400


def test_identidad_no_basta_con_la_ip():
    m = mgr()
    with pytest.raises(QuarantineError) as e:     # MAC observada distinta a la del inventario
        m.start("10.10.0.20", 30, learned, observed_ip="10.10.0.20", observed_mac="52:54:00:aa:bb:cc")
    assert e.value.status == 422
    with pytest.raises(QuarantineError) as e:     # MAC no aprendida en el puerto esperado
        m.start("lab-cliente", 30, lambda mac: 1)
    assert e.value.status == 422
    with pytest.raises(QuarantineError):          # MAC nunca vista
        m.start("lab-cliente", 30, lambda mac: None)


def test_evento_repetido_no_prolonga():
    m = mgr()
    q = m.start("lab-cliente", 30, learned)
    exp = q.expires_utc
    with pytest.raises(QuarantineError) as e:
        m.start("lab-cliente", 120, learned)
    assert e.value.status == 409 and m.active["lab-cliente"].expires_utc == exp
    assert m.counters["duplicadas"] == 1


def test_expiracion_y_restauracion_manual():
    m = mgr()
    m.start("lab-cliente", 15, learned)
    assert m.expire_due(utcnow() + timedelta(seconds=10)) == []
    ended = m.expire_due(utcnow() + timedelta(seconds=16))
    assert len(ended) == 1 and ended[0].end_reason == "expirada" and not m.active
    m.start("lab-cliente", 60, learned)
    r = m.release("lab-cliente")
    assert r.end_reason == "manual"
    assert m.counters["restauradas_auto"] == 1 and m.counters["restauradas_manual"] == 1
    with pytest.raises(QuarantineError) as e:
        m.release("lab-cliente")
    assert e.value.status == 404


def test_persistencia_y_recuperacion(tmp_path):
    m = mgr(tmp_path)
    m.start("lab-cliente", 60, learned)
    m2 = mgr(tmp_path)
    assert m2.load() == [] and "lab-cliente" in m2.active          # sigue activa tras reinicio
    m3 = mgr(tmp_path)
    expired = m3.load(now=utcnow() + timedelta(seconds=61))          # expiró durante el reinicio
    assert len(expired) == 1 and expired[0].end_reason == "expirada_durante_reinicio"
    assert not m3.active and m3.history[-1].end_reason == "expirada_durante_reinicio"


def test_politica_con_precedencia_de_cuarentena():
    m = mgr()
    pol = QuarantineAwarePolicy(AllowAllPolicy(), m.active_macs)
    assert pol.decide(1, 2, CLI_MAC, VIC_MAC).action == Action.FORWARD
    m.start("lab-cliente", 30, learned)
    d = pol.decide(1, 2, CLI_MAC, VIC_MAC)
    assert d.action == Action.DROP
    # Regresión: una decisión de cuarentena NUNCA debe instalarse como flujo (sobreviviría a la
    # cuarentena renovando su idle_timeout con cada reintento del cliente).
    assert d.install_flow is False
    assert pol.decide(1, 1, VIC_MAC, CLI_MAC).action == Action.DROP
    m.release("lab-cliente")
    assert pol.decide(1, 2, CLI_MAC, VIC_MAC).action == Action.FORWARD


class FakeOps:
    def __init__(self):
        self.calls = []

    def quarantine_snapshot(self):
        return {"active": []}

    def quarantine_start(self, body):
        self.calls.append(("start", body))
        return 201, {"ok": True}

    def quarantine_release(self, body):
        self.calls.append(("release", body))
        return 200, {"ok": True}


def _post(app, path, body, token=None):
    raw = json.dumps(body).encode() if not isinstance(body, bytes) else body
    env = {"REQUEST_METHOD": "POST", "PATH_INFO": path, "CONTENT_LENGTH": str(len(raw)),
           "wsgi.input": io.BytesIO(raw)}
    if token:
        env["HTTP_X_CENTINELA_TOKEN"] = token
    out = {}
    res = app(env, lambda s, h: out.update(status=s))
    return out["status"], json.loads(b"".join(res))


def test_api_post_exige_token(tmp_path):
    st = NetworkState(str(tmp_path / "s.json"), str(tmp_path / "e.jsonl"), 10, "t")
    ops = FakeOps()
    app = make_wsgi_app(st, ops=ops, token="x" * 32)
    assert _post(app, "/v1/quarantines", {"target": "lab-cliente"})[0].startswith("401")
    assert _post(app, "/v1/quarantines", {"target": "lab-cliente"}, token="malo")[0].startswith("401")
    assert _post(app, "/v1/quarantines", b"{no json", token="x" * 32)[0].startswith("400")
    assert _post(app, "/v1/quarantines", {"target": "lab-cliente"}, token="x" * 32)[0].startswith("201")
    assert _post(app, "/v1/quarantines/release", {"target": "lab-cliente"}, token="x" * 32)[0].startswith("200")
    assert [c[0] for c in ops.calls] == ["start", "release"]
    sin_ops = make_wsgi_app(st)
    assert _post(sin_ops, "/v1/quarantines", {"target": "x"}, token="x" * 32)[0].startswith("405")
