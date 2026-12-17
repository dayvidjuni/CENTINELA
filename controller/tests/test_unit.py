"""Pruebas unitarias de la lógica de aplicación del controlador (sin switch real).

Ejecutar: .venv-controller/bin/python -m pytest controller/tests -q
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from centinela_controller.config import ControllerConfig  # noqa: E402
from centinela_controller.policy import Action, build_policy  # noqa: E402
from centinela_controller.rest import make_wsgi_app  # noqa: E402
from centinela_controller.state import NetworkState  # noqa: E402

REPO_CFG = Path(__file__).resolve().parents[1] / "config" / "controller.yaml"


def test_config_del_repositorio_es_valida():
    cfg = ControllerConfig.load(str(REPO_CFG))
    assert cfg.rest_host == "127.0.0.1"
    assert cfg.monitor_ports == [10]
    assert cfg.port_names[1].startswith("expv0")


def test_config_rechaza_claves_desconocidas(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("flow_idle_timeut: 5\n")
    with pytest.raises(ValueError):
        ControllerConfig.load(str(p))


def test_politicas():
    allow = build_policy("allow_all", [])
    assert allow.decide(1, 1, "aa:aa:aa:aa:aa:aa", "bb:bb:bb:bb:bb:bb").action == Action.FORWARD
    deny = build_policy("static_deny", ["AA:AA:AA:AA:AA:AA"])
    assert deny.decide(1, 1, "aa:aa:aa:aa:aa:aa", "bb:bb:bb:bb:bb:bb").action == Action.DROP
    assert deny.decide(1, 1, "cc:cc:cc:cc:cc:cc", "bb:bb:bb:bb:bb:bb").action == Action.FORWARD
    with pytest.raises(ValueError):
        build_policy("inexistente", [])


def test_estado_aprende_y_persiste(tmp_path):
    st = NetworkState(str(tmp_path / "s.json"), str(tmp_path / "e.jsonl"), 10, "t")
    st.switch_up(1, "127.0.0.1:1", 254, 4)
    assert st.learn(1, "aa:aa:aa:aa:aa:aa", 1) is True
    assert st.learn(1, "aa:aa:aa:aa:aa:aa", 1) is False     # ya conocida
    assert st.learn(1, "aa:aa:aa:aa:aa:aa", 2) is True      # cambió de puerto
    st.event("prueba", "hola")
    st.persist()
    snap = json.loads((tmp_path / "s.json").read_text())
    assert snap["switches"][0]["dpid"] == "0000000000000001"
    assert (tmp_path / "e.jsonl").read_text().count("\n") == 1
    st.switch_down(1)
    assert "0000000000000001" not in st.mac_table


def _call(app, path, method="GET", qs=""):
    out = {}
    body = app({"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": qs},
               lambda status, headers: out.update(status=status))
    return out["status"], json.loads(b"".join(body))


def test_api_rest(tmp_path):
    st = NetworkState(str(tmp_path / "s.json"), str(tmp_path / "e.jsonl"), 10, "t")
    app = make_wsgi_app(st)
    assert _call(app, "/health")[0].startswith("200")
    assert _call(app, "/v1/status")[1]["controller"]["openflow"] == "1.3"
    assert _call(app, "/v1/events", qs="limit=abc")[0].startswith("400")
    assert _call(app, "/v1/flows", method="POST")[0].startswith("405")
    assert _call(app, "/nada")[0].startswith("404")
