"""Motor de políticas: separa la DECISIÓN (aplicación) del REENVÍO (red).

El controlador pregunta a la política antes de instalar un flujo. En esta fase la política
por defecto permite todo el tráfico aprendido; QuarantineAwarePolicy (fase 8) añade la
precedencia de las cuarentenas temporales sin tocar la lógica OpenFlow de app.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    FORWARD = "forward"
    DROP = "drop"


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str = ""
    # False: la decisión es TEMPORAL y no debe convertirse en un flujo OpenFlow (p. ej. una
    # cuarentena, que ya aplica el switch con flujos hard_timeout). Un flujo con idle_timeout se
    # renovaría con cada reintento del equipo y sobreviviría a la cuarentena.
    install_flow: bool = True


class Policy:
    """Interfaz base. Las subclases sobrescriben `decide`."""

    name = "base"

    def decide(self, dpid: int, in_port: int, eth_src: str, eth_dst: str) -> Decision:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name}


class AllowAllPolicy(Policy):
    name = "allow_all"

    def decide(self, dpid, in_port, eth_src, eth_dst):
        return Decision(Action.FORWARD, "permitido por defecto")


class StaticDenyPolicy(Policy):
    """Bloquea MACs listadas en la configuración (base para la cuarentena de la fase 8)."""

    name = "static_deny"

    def __init__(self, denied_macs: list[str]):
        self.denied = {m.lower() for m in denied_macs}

    def decide(self, dpid, in_port, eth_src, eth_dst):
        if eth_src.lower() in self.denied or eth_dst.lower() in self.denied:
            return Decision(Action.DROP, "MAC en lista de denegación estática")
        return Decision(Action.FORWARD, "no listada")

    def describe(self):
        return {"name": self.name, "denied_macs": sorted(self.denied)}


class QuarantineAwarePolicy(Policy):
    """Envuelve otra política: los equipos en cuarentena tienen precedencia absoluta (DROP).

    Es una segunda barrera: la cuarentena se aplica sobre todo con flujos OpenFlow de prioridad
    alta en el switch; esta comprobación evita que un Packet-In reinstale reenvío hacia o desde
    un equipo aislado (p. ej. si alguien borra los flujos a mano).
    """

    def __init__(self, base: Policy, quarantined_macs):
        self.base = base
        self.quarantined_macs = quarantined_macs   # callable → set[str]
        self.name = f"{base.name}+cuarentena"

    def decide(self, dpid, in_port, eth_src, eth_dst):
        q = self.quarantined_macs()
        if eth_src.lower() in q or eth_dst.lower() in q:
            return Decision(Action.DROP, "equipo en cuarentena temporal", install_flow=False)
        return self.base.decide(dpid, in_port, eth_src, eth_dst)

    def describe(self):
        return {"name": self.name, "base": self.base.describe(),
                "quarantined_macs": sorted(self.quarantined_macs())}


def build_policy(name: str, denied_macs: list[str]) -> Policy:
    if name == "allow_all":
        return AllowAllPolicy()
    if name == "static_deny":
        return StaticDenyPolicy(denied_macs)
    raise ValueError(f"Política desconocida: {name}")
