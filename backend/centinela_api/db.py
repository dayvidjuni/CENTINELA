"""Base de datos PROPIA de la API (sesiones, auditoría, histórico de métricas, recuperaciones y
demostraciones). La base de alertas del procesador se abre aparte, en modo SOLO LECTURA."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sesiones (
  token_hash TEXT PRIMARY KEY, usuario TEXT NOT NULL, rol TEXT NOT NULL, csrf TEXT NOT NULL,
  creada REAL NOT NULL, ultimo_uso REAL NOT NULL, expira REAL NOT NULL, ip TEXT
);
CREATE TABLE IF NOT EXISTS auditoria (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts_utc TEXT NOT NULL, usuario TEXT, accion TEXT NOT NULL,
  objeto TEXT, detalle TEXT, resultado TEXT, ip TEXT
);
CREATE TABLE IF NOT EXISTS metricas (ts INTEGER NOT NULL, serie TEXT NOT NULL, valor REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_metricas_serie_ts ON metricas(serie, ts);
CREATE INDEX IF NOT EXISTS ix_metricas_ts ON metricas(ts);
CREATE TABLE IF NOT EXISTS recuperaciones (
  cuarentena_id TEXT PRIMARY KEY, objetivo TEXT, fin_utc TEXT, recuperado_utc TEXT,
  recuperacion_ms REAL, motivo_fin TEXT, metodo TEXT
);
CREATE TABLE IF NOT EXISTS demostraciones (
  id TEXT PRIMARY KEY, escenario TEXT NOT NULL, modo TEXT NOT NULL, usuario TEXT,
  inicio_utc TEXT NOT NULL, fin_utc TEXT, estado TEXT NOT NULL, pasos TEXT, tiempos TEXT, resultado TEXT
);
"""


def utc_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)

    def execute(self, sql: str, args=()):
        with self._lock:
            return self.conn.execute(sql, args)

    def executemany(self, sql: str, rows):
        with self._lock:
            self.conn.execute("BEGIN")
            self.conn.executemany(sql, rows)
            self.conn.execute("COMMIT")

    def all(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, args)]

    def one(self, sql: str, args=()) -> dict | None:
        with self._lock:
            r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None

    # ------------------------------------------------------------ auditoría
    def audit(self, usuario: str | None, accion: str, objeto: str = "", detalle: dict | str = "",
              resultado: str = "ok", ip: str | None = None) -> None:
        if isinstance(detalle, dict):
            detalle = json.dumps(detalle, ensure_ascii=False)
        self.execute("INSERT INTO auditoria(ts_utc, usuario, accion, objeto, detalle, resultado, ip) "
                     "VALUES (?,?,?,?,?,?,?)", (utc_iso(), usuario, accion, objeto, detalle[:1000], resultado, ip))

    # ------------------------------------------------------------- retención
    def retention(self, metric_hours: int, audit_days: int) -> dict:
        now = time.time()
        a = self.execute("DELETE FROM metricas WHERE ts < ?", (int(now - metric_hours * 3600),)).rowcount
        b = self.execute("DELETE FROM sesiones WHERE expira < ?", (now,)).rowcount
        c = self.execute("DELETE FROM auditoria WHERE ts_utc < ?", (utc_iso(now - audit_days * 86400),)).rowcount
        return {"metricas_borradas": a, "sesiones_borradas": b, "auditoria_borrada": c}


class AlertsDB:
    """Acceso de SOLO LECTURA a la base del procesador de alertas (mode=ro: cualquier escritura falla)."""

    def __init__(self, path: str):
        self.path = path

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    def all(self, sql: str, args=()) -> list[dict]:
        c = self._conn()
        try:
            return [dict(r) for r in c.execute(sql, args)]
        finally:
            c.close()

    def one(self, sql: str, args=()) -> dict | None:
        r = self.all(sql, args)
        return r[0] if r else None

    def scalar(self, sql: str, args=()):
        c = self._conn()
        try:
            return c.execute(sql, args).fetchone()[0]
        finally:
            c.close()
