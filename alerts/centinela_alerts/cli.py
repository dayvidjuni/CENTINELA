"""Consultas de terminal (hora de Perú para la presentación; almacenamiento en UTC).

  python -m centinela_alerts.cli recientes [N] [--json]
  python -m centinela_alerts.cli alerta <id>
  python -m centinela_alerts.cli metricas
  python -m centinela_alerts.cli cuarentenas [--json]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import AlertsConfig
from .controller_client import ControllerClient
from .store import Store


def local(ts: str | None, tz: ZoneInfo) -> str:
    if not ts:
        return "—"
    return datetime.fromisoformat(ts).astimezone(tz).strftime("%d/%m %H:%M:%S")


def main(argv: list[str]) -> int:
    cfg = AlertsConfig.load()
    tz = ZoneInfo(cfg.display_timezone)
    cmd = argv[0] if argv else "recientes"
    as_json = "--json" in argv
    if cmd == "recientes":
        n = next((int(a) for a in argv[1:] if a.isdigit()), 15)
        rows = Store(cfg.database).recent(n)
        if as_json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        print(f"{'Hora (Perú)':15} {'SID':>8} {'Sev.':6} {'Política':12} {'Estado':12} {'Origen':12} Descripción / resultado")
        for r in rows:
            print(f"{local(r['fecha_evento_utc'], tz):15} {r['sid']:>8} {r['severidad']:6} {r['politica']:12} "
                  f"{r['estado']:12} {r['ip_origen']:12} {r['descripcion'][:60]}")
            print(f"{'':72}↳ {r['resultado']}")
        return 0
    if cmd == "alerta" and len(argv) > 1:
        r = Store(cfg.database).get(argv[1])
        print(json.dumps(r, ensure_ascii=False, indent=1) if r else "no encontrada")
        return 0 if r else 1
    if cmd == "metricas":
        with open(cfg.status_file, encoding="utf-8") as fh:
            print(fh.read())
        return 0
    if cmd == "cuarentenas":
        code, data = ControllerClient(cfg.controller_api, cfg.controller_token_file).quarantines()
        if as_json or code != 200:
            print(json.dumps(data, ensure_ascii=False, indent=1))
            return 0 if code == 200 else 1
        print(f"Activas: {len(data['active'])}   Contadores: {data['counters']}")
        for q in data["active"]:
            print(f"  ACTIVA {q['id']} {q['target']} ({q['ip']}) {q['duration_s']}s — quedan {q['remaining_s']}s — {q['reason']}")
        for q in data["history"][:10]:
            print(f"  {local(q['started_utc'], tz)} → {local(q['ended_utc'], tz)} {q['id']} {q['target']} "
                  f"{q['duration_s']}s fin={q['end_reason']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
