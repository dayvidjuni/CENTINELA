"""Configuración del controlador, independiente del código.

Se lee de un YAML (por defecto /etc/centinela/controller.yaml, o la ruta de la variable
CENTINELA_CONTROLLER_CONFIG). Cualquier clave ausente toma el valor por defecto.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, fields

import yaml

DEFAULT_PATH = "/etc/centinela/controller.yaml"


@dataclass
class ControllerConfig:
    # Reenvío
    flow_idle_timeout: int = 120          # s sin tráfico antes de expirar un flujo aprendido
    flow_hard_timeout: int = 0            # 0 = sin caducidad absoluta
    flow_priority: int = 10               # prioridad de los flujos aprendidos
    cookie: int = 0xCE4710                # identifica los flujos instalados por CENTINELA
    monitor_ports: list[int] = field(default_factory=lambda: [10])  # puertos espejo (mon0)
    # Orígenes ajenos al laboratorio que se descartan en el switch (MAC/máscara)
    drop_src_macs: list[str] = field(default_factory=list)
    port_names: dict[int, str] = field(default_factory=dict)        # etiquetas legibles
    # Estadísticas y estado
    stats_interval: int = 5               # s entre peticiones de estadísticas
    state_file: str = "/var/lib/centinela/controller/state.json"
    event_log: str = "/var/log/centinela/controller-events.jsonl"
    max_events: int = 500                 # eventos en memoria para la API
    # API de estado (solo lectura)
    rest_host: str = "127.0.0.1"
    rest_port: int = 8080
    # Políticas (estructura para fases posteriores)
    policy: str = "allow_all"
    denied_macs: list[str] = field(default_factory=list)
    # Topología conocida (fase 8): nombre → {ip, mac, port, quarantinable}
    inventory: dict = field(default_factory=dict)
    # Cuarentena temporal (fase 8)
    quarantine: dict = field(default_factory=lambda: {
        "allowed_durations": [15, 30, 60, 120], "default_duration": 30, "max_duration": 120,
        "priority": 200, "cookie": 0xCE4711,
        "state_file": "/var/lib/centinela/controller/quarantines.json"})
    # Token para operaciones que modifican estado en la API local (fichero solo legible por root/servicio)
    api_token_file: str = "/etc/centinela/controller-api.token"

    @classmethod
    def load(cls, path: str | None = None) -> "ControllerConfig":
        path = path or os.environ.get("CENTINELA_CONTROLLER_CONFIG", DEFAULT_PATH)
        data: dict = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Claves desconocidas en {path}: {sorted(unknown)}")
        cfg = cls(**data)
        cfg.port_names = {int(k): str(v) for k, v in cfg.port_names.items()}
        cfg.denied_macs = [m.lower() for m in cfg.denied_macs]
        return cfg
