#!/usr/bin/env python3
"""Cliente mínimo de la API de CENTINELA para scripts y pruebas (vía el túnel 127.0.0.1:8090).

  .venv-api/bin/python scripts/api_cli.py GET /estado
  .venv-api/bin/python scripts/api_cli.py POST /demostraciones '{"escenario":"completa"}'
  .venv-api/bin/python scripts/api_cli.py ESPERAR-DEMO 240
"""
import json
import sys
import time
from pathlib import Path

import httpx

B = "http://127.0.0.1:8090"
ROOT = Path(__file__).resolve().parents[1]


def sesion(usuario="admin") -> tuple[httpx.Client, str]:
    pw = (ROOT / "infrastructure" / "secrets" / f"dashboard_{usuario}.password").read_text().strip()
    c = httpx.Client(base_url=B + "/api/v1", headers={"Origin": B}, timeout=15)
    r = c.post("/auth/login", json={"usuario": usuario, "password": pw})
    r.raise_for_status()
    return c, r.json()["csrf"]


def main(a):
    c, csrf = sesion()
    if a[0] == "ESPERAR-DEMO":
        fin = time.time() + float(a[1])
        while time.time() < fin:
            d = c.get("/demostraciones/actual").json()["demo"]
            if d and d["estado"] != "en_curso":
                print(json.dumps(d, ensure_ascii=False))
                return 0 if d["estado"] == "completada" else 1
            time.sleep(1)
        print("tiempo agotado"); return 2
    if a[0] == "ESPERAR-CUARENTENA":
        fin = time.time() + float(a[1])
        while time.time() < fin:
            if c.get("/cuarentenas").json()["active"]:
                print("cuarentena activa"); return 0
            time.sleep(0.5)
        return 1
    r = c.request(a[0], a[1], json=json.loads(a[2]) if len(a) > 2 else None, headers={"X-CSRF-Token": csrf})
    print(r.status_code, r.text[:4000])
    return 0 if r.is_success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
