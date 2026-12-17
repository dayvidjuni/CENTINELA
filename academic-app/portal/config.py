"""Configuración por variables de entorno (los secretos nunca están en el código).

En la VM se cargan desde /etc/portal-academico/portal.env (0640 root:portal) vía systemd.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Settings:
    db_user: str
    db_password: str
    db_name: str
    db_socket: str
    session_idle_minutes: int
    session_absolute_hours: int
    cookie_secure: bool
    login_max_failures: int
    login_window_seconds: int

    @property
    def db_url(self) -> str:
        return (f"mysql+pymysql://{quote_plus(self.db_user)}:{quote_plus(self.db_password)}@/"
                f"{self.db_name}?unix_socket={self.db_socket}&charset=utf8mb4")


def load_settings(prefix: str = "PORTAL_") -> Settings:
    env = os.environ
    try:
        password = env[f"{prefix}DB_PASSWORD"]
    except KeyError as exc:
        raise RuntimeError(f"Falta la variable {prefix}DB_PASSWORD") from exc
    return Settings(
        db_user=env.get(f"{prefix}DB_USER", "portal_app"),
        db_password=password,
        db_name=env.get("PORTAL_DB_NAME", "portal_academico"),
        db_socket=env.get("PORTAL_DB_SOCKET", "/var/run/mysqld/mysqld.sock"),
        session_idle_minutes=int(env.get("PORTAL_SESSION_IDLE_MINUTES", "30")),
        session_absolute_hours=int(env.get("PORTAL_SESSION_ABSOLUTE_HOURS", "8")),
        cookie_secure=env.get("PORTAL_COOKIE_SECURE", "false").lower() == "true",
        login_max_failures=int(env.get("PORTAL_LOGIN_MAX_FAILURES", "5")),
        login_window_seconds=int(env.get("PORTAL_LOGIN_WINDOW_SECONDS", "300")),
    )
