"""Configuración del procesador (/etc/centinela/alerts.yaml o CENTINELA_ALERTS_CONFIG)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field, fields

import yaml

DEFAULT_PATH = "/etc/centinela/alerts.yaml"
POLICIES = {"informativa", "advertencia", "cuarentena", "observacion"}
SEVERITIES = {"baja", "media", "alta"}
ALLOWED_DURATIONS = (15, 30, 60, 120)


@dataclass
class AlertsConfig:
    eve_file: str = "/var/log/suricata/centinela/eve.json"
    database: str = "/var/lib/centinela/alerts/centinela-seguridad.db"
    status_file: str = "/var/lib/centinela/alerts/estado.json"
    poll_interval_s: float = 0.25
    status_interval_s: float = 5.0
    max_event_age_s: int = 120          # más antiguos nunca disparan cuarentena (relecturas)
    controller_api: str = "http://127.0.0.1:8080"
    controller_token_file: str = "/etc/centinela/controller-api.token"
    controller_timeout_s: float = 3.0
    display_timezone: str = "America/Lima"
    quarantine_duration_s: int = 30
    quarantine_authorized_sids: list[int] = field(default_factory=lambda: [9100003])
    default_policy: str = "observacion"
    rules: dict = field(default_factory=dict)          # sid → {politica, severidad, categoria}
    inventory: dict = field(default_factory=dict)      # nombre → {ip, mac}

    @classmethod
    def load(cls, path: str | None = None) -> "AlertsConfig":
        path = path or os.environ.get("CENTINELA_ALERTS_CONFIG", DEFAULT_PATH)
        data = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Claves desconocidas en {path}: {sorted(unknown)}")
        cfg = cls(**data)
        cfg.rules = {int(k): v for k, v in cfg.rules.items()}
        cfg.quarantine_authorized_sids = [int(s) for s in cfg.quarantine_authorized_sids]
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if self.quarantine_duration_s not in ALLOWED_DURATIONS:
            raise ValueError(f"quarantine_duration_s debe ser uno de {ALLOWED_DURATIONS}")
        if self.default_policy not in POLICIES:
            raise ValueError("default_policy inválida")
        for sid, r in self.rules.items():
            if r.get("politica") not in POLICIES or r.get("severidad") not in SEVERITIES:
                raise ValueError(f"Regla {sid}: política o severidad inválida")
            if r["politica"] == "cuarentena" and sid not in self.quarantine_authorized_sids:
                raise ValueError(f"Regla {sid}: cuarentena no autorizada explícitamente")
