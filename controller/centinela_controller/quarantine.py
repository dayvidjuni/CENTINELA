"""Gestor de cuarentenas temporales (lógica pura, sin OpenFlow: probada con pruebas unitarias).

Reglas de seguridad que impone:
- Solo se aíslan equipos del inventario marcados como `quarantinable` (en el laboratorio, solo
  Lab-Cliente). Lab-Victima, Lab-Centinela (puerto LOCAL), el anfitrión y cualquier equipo
  desconocido se rechazan siempre.
- Identidad verificada por topología: la MAC del inventario debe estar aprendida en el puerto
  experimental esperado, y la IP/MAC observadas en la alerta deben coincidir con el inventario.
  Una IP aislada nunca basta.
- Duración dentro de las permitidas (15/30/60/120 s) y nunca mayor que el máximo.
- Un evento repetido durante una cuarentena activa NO la prolonga (sin cuarentenas indefinidas).
- Estado persistente en JSON para recuperarse tras reinicios del controlador.
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

OFPP_LOCAL = 0xFFFFFFFE


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds") if dt else None


def parse_iso(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


class QuarantineError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


@dataclass
class Host:
    name: str
    ip: str
    mac: str
    port: int
    quarantinable: bool = False


@dataclass
class Quarantine:
    id: str
    target: str
    ip: str
    mac: str
    port: int
    duration_s: int
    started_utc: str
    expires_utc: str
    reason: str = ""
    alert_id: str | None = None
    requested_by: str = ""
    ended_utc: str | None = None
    end_reason: str | None = None       # expirada | manual | expirada_durante_reinicio
    apply_ms: float | None = None
    extra: dict = field(default_factory=dict)

    def remaining_s(self, now: datetime | None = None) -> float:
        return max(0.0, (parse_iso(self.expires_utc) - (now or utcnow())).total_seconds())


class QuarantineManager:
    def __init__(self, inventory: dict, allowed_durations: list[int], default_duration: int,
                 max_duration: int, state_file: str | None, history_size: int = 100):
        self.hosts: dict[str, Host] = {}
        for name, h in inventory.items():
            port = OFPP_LOCAL if str(h["port"]).upper() == "LOCAL" else int(h["port"])
            self.hosts[name] = Host(name, str(h["ip"]), str(h["mac"]).lower(), port,
                                    bool(h.get("quarantinable", False)))
        self.allowed = sorted(int(d) for d in allowed_durations)
        self.max_duration = int(max_duration)
        if default_duration not in self.allowed or default_duration > self.max_duration:
            raise ValueError("default_duration no permitida")
        self.default_duration = int(default_duration)
        self.state_file = state_file
        self.history_size = history_size
        self.active: dict[str, Quarantine] = {}          # target -> cuarentena
        self.history: list[Quarantine] = []
        self.counters = {"aplicadas": 0, "restauradas_auto": 0, "restauradas_manual": 0,
                         "rechazadas": 0, "duplicadas": 0, "reconciliaciones": 0}

    # ----------------------------------------------------------- persistencia
    def load(self, now: datetime | None = None) -> list[Quarantine]:
        """Carga el estado. Devuelve las cuarentenas que expiraron mientras no había controlador."""
        now = now or utcnow()
        expired: list[Quarantine] = []
        if not self.state_file or not os.path.exists(self.state_file):
            return expired
        with open(self.state_file, encoding="utf-8") as fh:
            data = json.load(fh)
        self.counters.update(data.get("counters", {}))
        self.history = [Quarantine(**q) for q in data.get("history", [])]
        for q in (Quarantine(**q) for q in data.get("active", [])):
            if q.remaining_s(now) > 0:
                self.active[q.target] = q
            else:
                self._end(q, "expirada_durante_reinicio", now)
                self.counters["restauradas_auto"] += 1
                expired.append(q)
        self.persist()
        return expired

    def persist(self) -> None:
        if not self.state_file:
            return
        tmp = self.state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"active": [asdict(q) for q in self.active.values()],
                       "history": [asdict(q) for q in self.history[-self.history_size:]],
                       "counters": self.counters}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.state_file)

    # -------------------------------------------------------------- consulta
    def host_by(self, target: str) -> Host | None:
        if target in self.hosts:
            return self.hosts[target]
        return next((h for h in self.hosts.values() if h.ip == target), None)

    def active_macs(self) -> set[str]:
        return {q.mac for q in self.active.values()}

    def snapshot(self, now: datetime | None = None) -> dict:
        now = now or utcnow()
        act = []
        for q in self.active.values():
            d = asdict(q)
            d["remaining_s"] = round(q.remaining_s(now), 1)
            act.append(d)
        return {"active": act, "history": [asdict(q) for q in self.history[-50:]][::-1],
                "counters": dict(self.counters),
                "config": {"allowed_durations": self.allowed, "default_duration": self.default_duration,
                           "max_duration": self.max_duration,
                           "quarantinable": [h.name for h in self.hosts.values() if h.quarantinable],
                           "protected": [h.name for h in self.hosts.values() if not h.quarantinable]}}

    # ------------------------------------------------------------- operaciones
    def validate(self, target: str, learned_port_of, observed_ip: str | None = None,
                 observed_mac: str | None = None) -> Host:
        """learned_port_of(mac) → puerto donde el controlador aprendió la MAC (o None)."""
        host = self.host_by(target)
        if host is None:
            self.counters["rechazadas"] += 1
            raise QuarantineError(403, "desconocido", f"'{target}' no pertenece al inventario del laboratorio")
        if not host.quarantinable or host.port == OFPP_LOCAL:
            self.counters["rechazadas"] += 1
            raise QuarantineError(403, "protegido", f"{host.name} está protegido: nunca se aísla")
        if observed_ip and observed_ip != host.ip:
            self.counters["rechazadas"] += 1
            raise QuarantineError(422, "identidad", f"IP observada {observed_ip} ≠ inventario {host.ip}")
        if observed_mac and observed_mac.lower() != host.mac:
            self.counters["rechazadas"] += 1
            raise QuarantineError(422, "identidad", f"MAC observada {observed_mac} ≠ inventario {host.mac}")
        learned = learned_port_of(host.mac)
        if learned != host.port:
            self.counters["rechazadas"] += 1
            raise QuarantineError(422, "identidad",
                                  f"MAC {host.mac} no observada en el puerto esperado {host.port} (aprendida: {learned})")
        return host

    def start(self, target: str, duration_s: int | None, learned_port_of, reason: str = "",
              alert_id: str | None = None, requested_by: str = "", observed_ip: str | None = None,
              observed_mac: str | None = None, now: datetime | None = None) -> Quarantine:
        now = now or utcnow()
        duration = self.default_duration if duration_s is None else int(duration_s)
        if duration not in self.allowed or duration > self.max_duration:
            self.counters["rechazadas"] += 1
            raise QuarantineError(400, "duracion", f"Duración {duration}s no permitida; use {self.allowed}")
        host = self.validate(target, learned_port_of, observed_ip, observed_mac)
        if host.name in self.active:
            self.counters["duplicadas"] += 1
            q = self.active[host.name]
            raise QuarantineError(409, "activa",
                                  f"{host.name} ya está en cuarentena ({q.remaining_s(now):.0f}s restantes); no se prolonga")
        q = Quarantine(id=uuid.uuid4().hex[:12], target=host.name, ip=host.ip, mac=host.mac,
                       port=host.port, duration_s=duration, started_utc=iso(now),
                       expires_utc=iso(now + timedelta(seconds=duration)), reason=reason,
                       alert_id=alert_id, requested_by=requested_by)
        self.active[host.name] = q
        self.counters["aplicadas"] += 1
        self.persist()
        return q

    def release(self, target: str, reason: str = "manual", now: datetime | None = None) -> Quarantine:
        host = self.host_by(target)
        name = host.name if host else target
        q = self.active.get(name)
        if q is None:
            raise QuarantineError(404, "inactiva", f"{name} no está en cuarentena")
        self._end(q, reason, now or utcnow())
        self.counters["restauradas_manual" if reason == "manual" else "restauradas_auto"] += 1
        self.persist()
        return q

    def expire_due(self, now: datetime | None = None) -> list[Quarantine]:
        now = now or utcnow()
        due = [q for q in self.active.values() if q.remaining_s(now) <= 0]
        for q in due:
            self._end(q, "expirada", now)
            self.counters["restauradas_auto"] += 1
        if due:
            self.persist()
        return due

    def _end(self, q: Quarantine, reason: str, now: datetime) -> None:
        q.ended_utc, q.end_reason = iso(now), reason
        self.active.pop(q.target, None)
        self.history.append(q)
        self.history = self.history[-self.history_size:]
