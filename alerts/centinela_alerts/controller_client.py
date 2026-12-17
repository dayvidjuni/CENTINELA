"""Cliente mínimo (biblioteca estándar) de la API local del controlador OS-Ken."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class ControllerClient:
    def __init__(self, base_url: str, token_file: str, timeout: float = 3.0):
        self.base = base_url.rstrip("/")
        self.token_file = token_file
        self.timeout = timeout

    def _token(self) -> str:
        with open(self.token_file, encoding="utf-8") as fh:
            return fh.read().strip()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
            req.add_header("X-Centinela-Token", self._token())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {"error": str(e)}
        except (urllib.error.URLError, OSError, ValueError) as e:
            return 0, {"error": f"controlador no disponible: {e}"}

    def health(self):
        return self._req("GET", "/health")

    def status(self):
        return self._req("GET", "/v1/status")

    def quarantines(self):
        return self._req("GET", "/v1/quarantines")

    def quarantine(self, **body):
        return self._req("POST", "/v1/quarantines", body)

    def release(self, target: str, requested_by: str):
        return self._req("POST", "/v1/quarantines/release", {"target": target, "requested_by": requested_by})
