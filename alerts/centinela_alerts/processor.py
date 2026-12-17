"""Bucle principal del procesador de alertas.

Flujo por línea EVE: JSON → validación → normalización → registro (deduplicado, con la posición
del lector en la misma transacción) → decisión de política → acción → resultado.

Políticas (configurables por SID en /etc/centinela/alerts.yaml):
  informativa  registrar, mantener conectividad, incrementar métricas
  advertencia  registrar, mantener conectividad, marcar para revisión
  cuarentena   solo SID autorizados, solo equipos aislables del inventario, identidad IP+MAC
               verificada aquí y de nuevo en el controlador (MAC aprendida en su puerto)
  observacion  reglas generales (ET Open): solo registro
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

from . import __version__
from .config import AlertsConfig
from .controller_client import ControllerClient
from .eve import EveTailer
from .metrics import build_status
from .normalize import InvalidEvent, normalize_alert, parse_suricata_ts
from .store import Store, now_utc

log = logging.getLogger("centinela.alerts")


def ms_between(a: datetime, b: datetime) -> float:
    return round((b - a).total_seconds() * 1000, 3)


class Processor:
    def __init__(self, cfg: AlertsConfig, store: Store | None = None, client=None):
        self.cfg = cfg
        os.makedirs(os.path.dirname(cfg.database), exist_ok=True)
        self.store = store or Store(cfg.database)
        self.client = client or ControllerClient(cfg.controller_api, cfg.controller_token_file,
                                                 cfg.controller_timeout_s)
        inode, offset = self.store.reader_state(cfg.eve_file)
        self.tailer = EveTailer(cfg.eve_file, inode, offset)
        self.started = time.monotonic()
        self.stats = {"lineas": 0, "alertas_nuevas": 0, "duplicadas": 0, "json_invalido": 0,
                      "eventos_invalidos": 0, "otros_eventos": 0, "errores_accion": 0,
                      "ultima_alerta_utc": None}
        self._running = True
        self._last_status = 0.0

    # -------------------------------------------------------------- políticas
    def _host_for(self, ip: str, mac: str | None):
        for name, h in self.cfg.inventory.items():
            if h["ip"] == ip:
                return name, h, (mac or "").lower() == str(h["mac"]).lower()
        return None, None, False

    def decide_and_act(self, a, aid: str, ingest: datetime, t0: float) -> dict:
        pol = a.politica
        if pol == "informativa":
            return dict(estado="registrada", accion="registrar", resultado="conectividad mantenida")
        if pol == "advertencia":
            return dict(estado="en_revision", accion="registrar y marcar para revisión",
                        resultado="conectividad mantenida; pendiente de revisión", revision=True)
        if pol == "observacion":
            return dict(estado="observada", accion="observar", resultado="solo registro (regla general)")
        # ---- cuarentena
        if a.sid not in self.cfg.quarantine_authorized_sids:
            return dict(estado="rechazada", accion="ninguna", resultado=f"SID {a.sid} no autorizado para cuarentena")
        age = (ingest - a.event_ts).total_seconds()
        if age > self.cfg.max_event_age_s:
            return dict(estado="omitida", accion="ninguna",
                        resultado=f"evento antiguo ({age:.0f}s): no se actúa sobre relecturas")
        name, host, mac_ok = self._host_for(a.src_ip, a.src_mac)
        if host is None:
            return dict(estado="rechazada", accion="ninguna",
                        resultado=f"origen {a.src_ip} fuera del inventario aislable")
        if not mac_ok:
            return dict(estado="rechazada", accion="ninguna",
                        resultado=f"identidad no verificada: MAC {a.src_mac} ≠ inventario")
        dur = self.cfg.quarantine_duration_s
        code, resp = self.client.quarantine(
            target=name, duration_s=dur, reason=f"SID {a.sid}: {a.signature}", alert_id=aid,
            observed_ip=a.src_ip, observed_mac=a.src_mac, requested_by="procesador-alertas")
        if code == 201:
            q = resp["quarantine"]
            applied = datetime.fromisoformat(q["extra"]["applied_utc"])
            return dict(estado="mitigada", accion="cuarentena", duracion_s=q["duration_s"],
                        cuarentena_id=q["id"], latencia_politica_ms=ms_between(a.event_ts, applied),
                        resultado=f"aplicada: {name} aislado {q['duration_s']}s (cuarentena {q['id']}, "
                                  f"OpenFlow en {q['apply_ms']} ms)")
        if code == 409:
            return dict(estado="agrupada", accion="ninguna",
                        resultado="cuarentena ya activa: no se prolonga (evento repetido)")
        if code in (400, 403, 404, 422):
            return dict(estado="rechazada", accion="ninguna",
                        resultado=f"rechazada por el controlador: {resp.get('error')}")
        self.stats["errores_accion"] += 1
        return dict(estado="error", accion="cuarentena", resultado=f"error ({code}): {resp.get('error')}")

    # ------------------------------------------------------------ procesamiento
    def handle_line(self, line: bytes, inode: int, offset: int) -> None:
        t0 = time.perf_counter()
        self.stats["lineas"] += 1
        try:
            ev = json.loads(line)
        except ValueError:
            self.stats["json_invalido"] += 1
            self.store.add_error("json_invalido", line[:200].decode("utf-8", "replace"))
            return
        if not isinstance(ev, dict):
            self.stats["json_invalido"] += 1
            return
        et = ev.get("event_type")
        if et == "stats":
            try:
                self.store.save_sensor_stats(parse_suricata_ts(ev.get("timestamp")).isoformat(),
                                             ev.get("stats", {}))
            except InvalidEvent:
                pass
            return
        if et != "alert":
            self.stats["otros_eventos"] += 1
            return
        try:
            a = normalize_alert(ev, self.cfg.rules, self.cfg.default_policy)
        except InvalidEvent as exc:
            self.stats["eventos_invalidos"] += 1
            self.store.add_error("evento_invalido", str(exc))
            return
        ingest = datetime.now(timezone.utc)
        huella = hashlib.sha256(line.rstrip(b"\n")).hexdigest()
        aid = self.store.insert_alert(a, huella, ingest.isoformat(timespec="milliseconds"),
                                      ms_between(a.event_ts, ingest), self.cfg.eve_file, inode, offset)
        if aid is None:
            self.stats["duplicadas"] += 1
            return
        self.stats["alertas_nuevas"] += 1
        self.stats["ultima_alerta_utc"] = ingest.isoformat(timespec="milliseconds")
        self._act(a, aid, ingest, t0)

    def _act(self, a, aid, ingest, t0):
        try:
            r = self.decide_and_act(a, aid, ingest, t0)
        except Exception as exc:  # noqa: BLE001 — una acción fallida no detiene el procesador
            log.exception("error al aplicar la política")
            self.stats["errores_accion"] += 1
            r = dict(estado="error", accion="ninguna", resultado=f"excepción: {exc.__class__.__name__}")
        self.store.finish_alert(aid, r["estado"], r["accion"], r["resultado"],
                                (time.perf_counter() - t0) * 1000, r.get("duracion_s"),
                                r.get("cuarentena_id"), r.get("latencia_politica_ms"),
                                r.get("revision", False))
        log.info("alerta %s SID %s %s→%s [%s/%s] %s: %s", aid[:8], a.sid, a.src_ip, a.dest_ip,
                 a.severidad, a.politica, r["estado"], r["resultado"])

    def recover_pending(self) -> int:
        """Alertas registradas pero sin acción (caída entre registro y acción)."""
        n = 0
        for row in self.store.pending():
            from .normalize import NormalizedAlert  # import local para evitar ciclo en tipos
            a = NormalizedAlert(
                event_ts=datetime.fromisoformat(row["fecha_evento_utc"]), src_ip=row["ip_origen"],
                dest_ip=row["ip_destino"], src_port=row["puerto_origen"], dest_port=row["puerto_destino"],
                proto=row["protocolo"], app_proto=row["protocolo_app"], src_mac=row["mac_origen"],
                dest_mac=row["mac_destino"], flow_id=row["flow_id"], community_id=row["community_id"],
                sid=row["sid"], gid=row["gid"], rev=row["rev"], signature=row["descripcion"],
                suricata_category=row["categoria_suricata"], suricata_severity=row["severidad_suricata"],
                categoria=row["categoria"], severidad=row["severidad"], politica=row["politica"])
            self._act(a, row["id"], datetime.now(timezone.utc), time.perf_counter())
            n += 1
        return n

    def write_status(self) -> None:
        status = build_status(self)
        tmp = self.cfg.status_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(status, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.cfg.status_file)

    def run_once(self, max_lines: int = 500) -> int:
        lines = self.tailer.poll(max_lines)
        for line, inode, offset in lines:
            self.handle_line(line, inode, offset)
        if lines:
            _, inode, offset = lines[-1]
            self.store.save_offset(self.cfg.eve_file, inode, offset)
        return len(lines)

    def run(self) -> None:
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "_running", False))
        n = self.recover_pending()
        self.store.audit("procesador", "inicio", f"versión {__version__}; pendientes recuperadas: {n}")
        log.info("procesador %s iniciado; eve=%s; desplazamiento=%s", __version__,
                 self.cfg.eve_file, self.tailer.saved_offset)
        while self._running:
            if not self.run_once():
                time.sleep(self.cfg.poll_interval_s)
            if time.monotonic() - self._last_status >= self.cfg.status_interval_s:
                try:
                    self.write_status()
                except Exception:  # noqa: BLE001
                    log.exception("no se pudo escribir el estado")
                self._last_status = time.monotonic()
        self.store.audit("procesador", "parada", "SIGTERM")
        self.tailer.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    Processor(AlertsConfig.load()).run()


if __name__ == "__main__":
    main()
