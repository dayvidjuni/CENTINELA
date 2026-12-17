"""Configuración de la API (/etc/centinela/api.yaml o CENTINELA_API_CONFIG)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field, fields

import yaml

DEFAULT_PATH = "/etc/centinela/api.yaml"


@dataclass
class Settings:
    listen_host: str = "127.0.0.1"
    listen_port: int = 8090
    allowed_origins: list[str] = field(default_factory=lambda: ["http://127.0.0.1:8090", "http://localhost:8090"])
    database: str = "/var/lib/centinela/api/centinela-api.db"
    alerts_db: str = "/var/lib/centinela/alerts/centinela-seguridad.db"
    alerts_status: str = "/var/lib/centinela/alerts/estado.json"
    alerts_config: str = "/etc/centinela/alerts.yaml"
    controller_api: str = "http://127.0.0.1:8080"
    controller_token_file: str = "/etc/centinela/controller-api.token"
    agent_token_file: str = "/etc/centinela/agent.token"
    users_file: str = "/etc/centinela/dashboard-users.json"
    static_dir: str = "/opt/centinela/dashboard"
    collect_interval_s: float = 5.0
    live_interval_s: float = 1.0
    retention_hours: int = 48
    audit_retention_days: int = 90
    session_idle_minutes: int = 120
    session_absolute_hours: int = 12
    login_max_failures: int = 5
    login_window_seconds: int = 300
    display_timezone: str = "America/Lima"
    local_services: list[str] = field(default_factory=lambda: [
        "openvswitch-switch", "centinela-ovs", "centinela-controller", "centinela-suricata",
        "centinela-alerts", "centinela-api"])
    # Inventario real del laboratorio (3 VMs). Los servicios se agrupan dentro de cada VM.
    devices: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | None = None) -> "Settings":
        path = path or os.environ.get("CENTINELA_API_CONFIG", DEFAULT_PATH)
        data = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Claves desconocidas en {path}: {sorted(unknown)}")
        return cls(**data)

    def device(self, name: str) -> dict | None:
        return next((d for d in self.devices if d["nombre"] == name), None)

    def device_by_ip(self, ip: str | None) -> dict | None:
        return next((d for d in self.devices if ip and ip in (d.get("ip_exp"), d.get("ip_mgmt"))), None)
