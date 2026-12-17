"""Estado observable del controlador y registro de eventos.

No contiene lógica OpenFlow: solo guarda lo que app.py observa (switches, tabla MAC,
flujos, puertos, eventos) y lo publica como instantánea JSON y como líneas JSONL.
Todo se ejecuta en el hilo verde de OS-Ken (eventlet), por lo que no hace falta bloquear.
"""
from __future__ import annotations

import json
import logging
import os
import time
from collections import deque
from datetime import datetime, timezone

LOG = logging.getLogger("centinela.state")


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def dpid_str(dpid: int) -> str:
    return f"{dpid:016x}"


class NetworkState:
    def __init__(self, state_file: str, event_log: str, max_events: int, version: str):
        self.state_file = state_file
        self.event_log = event_log
        self.started_at = now_iso()
        self.started_mono = time.monotonic()
        self.version = version
        self.switches: dict[str, dict] = {}          # dpid -> info
        self.mac_table: dict[str, dict[str, dict]] = {}  # dpid -> mac -> {port, seen}
        self.flows: dict[str, list[dict]] = {}       # dpid -> flujos (última consulta)
        self.ports: dict[str, list[dict]] = {}       # dpid -> puertos (última consulta)
        self.events: deque[dict] = deque(maxlen=max_events)
        self.counters = {"packet_in": 0, "flows_installed": 0, "flows_removed": 0,
                         "floods": 0, "drops_policy": 0}
        self.policy: dict = {}
        for p in (state_file, event_log):
            os.makedirs(os.path.dirname(p), exist_ok=True)

    # ---------------------------------------------------------------- eventos
    def event(self, kind: str, message: str, level: str = "info", **data) -> None:
        ev = {"ts": now_iso(), "type": kind, "level": level, "message": message, **data}
        self.events.append(ev)
        try:
            with open(self.event_log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        except OSError as exc:  # el registro nunca debe tumbar el controlador
            LOG.warning("No se pudo escribir el registro de eventos: %s", exc)
        getattr(LOG, "warning" if level == "warning" else "info")("%s: %s", kind, message)

    # -------------------------------------------------------------- switches
    def switch_up(self, dpid: int, address: str, n_tables: int, ofp_version: int) -> None:
        d = dpid_str(dpid)
        self.switches[d] = {"dpid": d, "address": address, "connected": True,
                            "connected_at": now_iso(), "n_tables": n_tables,
                            "ofp_version": ofp_version}
        self.mac_table.setdefault(d, {})

    def switch_down(self, dpid: int) -> None:
        d = dpid_str(dpid)
        if d in self.switches:
            self.switches[d].update(connected=False, disconnected_at=now_iso())
        self.mac_table.pop(d, None)   # al reconectar se vuelve a aprender

    def learn(self, dpid: int, mac: str, port: int) -> bool:
        """Devuelve True si la MAC es nueva o cambió de puerto."""
        table = self.mac_table.setdefault(dpid_str(dpid), {})
        prev = table.get(mac)
        table[mac] = {"port": port, "seen": now_iso()}
        return prev is None or prev["port"] != port

    # ------------------------------------------------------------- instantánea
    def snapshot(self) -> dict:
        return {
            "controller": {"version": self.version, "started_at": self.started_at,
                           "uptime_s": int(time.monotonic() - self.started_mono),
                           "openflow": "1.3", "counters": dict(self.counters),
                           "policy": self.policy},
            "switches": list(self.switches.values()),
            "mac_table": self.mac_table,
            "flows": self.flows,
            "ports": self.ports,
            "events": list(self.events)[-50:],
            "generated_at": now_iso(),
        }

    def persist(self) -> None:
        tmp = self.state_file + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.snapshot(), fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.state_file)
        except OSError as exc:
            LOG.warning("No se pudo guardar el estado: %s", exc)
