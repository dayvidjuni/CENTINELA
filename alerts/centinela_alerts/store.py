"""Almacén SQLite de seguridad de CENTINELA (independiente de la BD académica de Lab-Victima).

Todas las fechas en UTC (ISO 8601). La deduplicación se basa en la huella SHA-256 de la línea
EVE original: una misma alerta nunca se registra (ni se actúa sobre ella) dos veces.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS alertas (
  id TEXT PRIMARY KEY,
  huella TEXT NOT NULL UNIQUE,
  fecha_evento_utc TEXT NOT NULL,
  fecha_ingesta_utc TEXT NOT NULL,
  ip_origen TEXT, puerto_origen INTEGER, ip_destino TEXT, puerto_destino INTEGER,
  protocolo TEXT, protocolo_app TEXT, mac_origen TEXT, mac_destino TEXT,
  flow_id INTEGER, community_id TEXT,
  sid INTEGER NOT NULL, gid INTEGER, rev INTEGER,
  descripcion TEXT NOT NULL, categoria_suricata TEXT, severidad_suricata INTEGER,
  categoria TEXT NOT NULL, severidad TEXT NOT NULL, politica TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'pendiente',
  accion TEXT, accion_duracion_s INTEGER, resultado TEXT, cuarentena_id TEXT,
  revision INTEGER NOT NULL DEFAULT 0,
  tiempo_procesamiento_ms REAL, latencia_deteccion_ms REAL, latencia_politica_ms REAL,
  http_host TEXT, http_ruta TEXT
);
CREATE INDEX IF NOT EXISTS ix_alertas_fecha ON alertas(fecha_evento_utc);
CREATE INDEX IF NOT EXISTS ix_alertas_estado ON alertas(estado);
CREATE TABLE IF NOT EXISTS lector (
  fichero TEXT PRIMARY KEY, inodo INTEGER, desplazamiento INTEGER, actualizado_utc TEXT
);
CREATE TABLE IF NOT EXISTS sensor_stats (
  id INTEGER PRIMARY KEY CHECK (id = 1), fecha_utc TEXT, datos TEXT
);
CREATE TABLE IF NOT EXISTS errores (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha_utc TEXT, tipo TEXT, detalle TEXT
);
CREATE TABLE IF NOT EXISTS auditoria (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha_utc TEXT, actor TEXT, accion TEXT, detalle TEXT
);
"""


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)

    # ------------------------------------------------------------ lector
    def reader_state(self, fichero: str) -> tuple[int | None, int]:
        r = self.db.execute("SELECT inodo, desplazamiento FROM lector WHERE fichero=?", (fichero,)).fetchone()
        return (r["inodo"], r["desplazamiento"]) if r else (None, 0)

    def _save_offset(self, fichero, inode, offset):
        self.db.execute("INSERT INTO lector(fichero, inodo, desplazamiento, actualizado_utc) VALUES (?,?,?,?) "
                        "ON CONFLICT(fichero) DO UPDATE SET inodo=excluded.inodo, "
                        "desplazamiento=excluded.desplazamiento, actualizado_utc=excluded.actualizado_utc",
                        (fichero, inode, offset, now_utc()))

    def save_offset(self, fichero, inode, offset):
        self._save_offset(fichero, inode, offset)

    # ------------------------------------------------------------ alertas
    def insert_alert(self, a, huella: str, ingest_utc: str, latency_ms: float,
                     fichero: str, inode: int, offset: int) -> str | None:
        """Inserta la alerta y la posición del lector en una transacción. None si es duplicada."""
        aid = uuid.uuid4().hex
        self.db.execute("BEGIN IMMEDIATE")
        try:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO alertas(id, huella, fecha_evento_utc, fecha_ingesta_utc, ip_origen, "
                "puerto_origen, ip_destino, puerto_destino, protocolo, protocolo_app, mac_origen, mac_destino, "
                "flow_id, community_id, sid, gid, rev, descripcion, categoria_suricata, severidad_suricata, "
                "categoria, severidad, politica, latencia_deteccion_ms, http_host, http_ruta) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (aid, huella, a.event_ts.isoformat(timespec="milliseconds"), ingest_utc, a.src_ip,
                 a.src_port, a.dest_ip, a.dest_port, a.proto, a.app_proto, a.src_mac, a.dest_mac,
                 a.flow_id, a.community_id, a.sid, a.gid, a.rev, a.signature, a.suricata_category,
                 a.suricata_severity, a.categoria, a.severidad, a.politica, latency_ms,
                 a.http_host, a.http_path))
            self._save_offset(fichero, inode, offset)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return aid if cur.rowcount == 1 else None

    def finish_alert(self, aid: str, estado: str, accion: str, resultado: str,
                     processing_ms: float, duracion_s: int | None = None,
                     cuarentena_id: str | None = None, latencia_politica_ms: float | None = None,
                     revision: bool = False):
        self.db.execute("UPDATE alertas SET estado=?, accion=?, resultado=?, tiempo_procesamiento_ms=?, "
                        "accion_duracion_s=?, cuarentena_id=?, latencia_politica_ms=?, revision=? WHERE id=?",
                        (estado, accion, resultado, round(processing_ms, 3), duracion_s, cuarentena_id,
                         latencia_politica_ms, int(revision), aid))

    def pending(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM alertas WHERE estado='pendiente'").fetchall()

    def recent(self, n: int = 20) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM alertas ORDER BY fecha_evento_utc DESC, fecha_ingesta_utc DESC LIMIT ?", (n,))]

    def get(self, aid: str) -> dict | None:
        r = self.db.execute("SELECT * FROM alertas WHERE id=?", (aid,)).fetchone()
        return dict(r) if r else None

    # --------------------------------------------------------- estadísticas
    def save_sensor_stats(self, fecha_utc: str, datos: dict):
        self.db.execute("INSERT INTO sensor_stats(id, fecha_utc, datos) VALUES (1,?,?) "
                        "ON CONFLICT(id) DO UPDATE SET fecha_utc=excluded.fecha_utc, datos=excluded.datos",
                        (fecha_utc, json.dumps(datos)))

    def sensor_stats(self) -> tuple[str | None, dict | None]:
        r = self.db.execute("SELECT fecha_utc, datos FROM sensor_stats WHERE id=1").fetchone()
        return (r["fecha_utc"], json.loads(r["datos"])) if r else (None, None)

    def add_error(self, tipo: str, detalle: str):
        self.db.execute("INSERT INTO errores(fecha_utc, tipo, detalle) VALUES (?,?,?)",
                        (now_utc(), tipo, detalle[:500]))
        self.db.execute("DELETE FROM errores WHERE id NOT IN (SELECT id FROM errores ORDER BY id DESC LIMIT 1000)")

    def audit(self, actor: str, accion: str, detalle: str):
        self.db.execute("INSERT INTO auditoria(fecha_utc, actor, accion, detalle) VALUES (?,?,?,?)",
                        (now_utc(), actor, accion, detalle[:500]))

    def counts(self, column: str) -> dict:
        assert column in {"severidad", "categoria", "politica", "estado", "accion"}
        return {r[0] or "—": r[1] for r in self.db.execute(
            f"SELECT {column}, COUNT(*) FROM alertas GROUP BY {column}")}

    def scalar(self, sql: str, args=()):
        return self.db.execute(sql, args).fetchone()[0]

    def column_values(self, sql: str, args=()) -> list:
        return [r[0] for r in self.db.execute(sql, args)]
