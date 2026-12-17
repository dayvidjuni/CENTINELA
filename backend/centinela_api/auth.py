"""Autenticación administrativa, sesiones, CSRF, orígenes y roles.

- Usuarios en /etc/centinela/dashboard-users.json con hash scrypt (nunca contraseñas en claro).
- Roles: `admin` (puede ejecutar acciones predefinidas) y `observador` (solo lectura).
- Sesión: token aleatorio en cookie HttpOnly + SameSite=Strict; en la BD solo su SHA-256.
- CSRF: las operaciones que cambian estado exigen la cabecera X-CSRF-Token ligada a la sesión
  y un Origin permitido (si el navegador lo envía).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

COOKIE = "centinela_session"
N, R, P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=64, maxmem=64 * 2**20)
    return f"scrypt${N}${R}${P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, s, d = stored.split("$")
        if algo != "scrypt":
            return False
        exp = base64.b64decode(d)
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(s), n=int(n), r=int(r), p=int(p),
                            dklen=len(exp), maxmem=64 * 2**20)
        return hmac.compare_digest(dk, exp)
    except (ValueError, TypeError):
        return False


DUMMY = hash_password(secrets.token_urlsafe(12))


def token_hash(t: str) -> str:
    return hashlib.sha256(t.encode("ascii", "ignore")).hexdigest()


class Users:
    def __init__(self, path: str):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.users = {u["usuario"]: u for u in data["usuarios"]}

    def check(self, usuario: str, password: str) -> dict | None:
        u = self.users.get(usuario)
        ok = verify_password(password, u["hash"] if u else DUMMY)
        return u if (u and ok) else None


class Limiter:
    def __init__(self, max_failures: int, window: int):
        self.max, self.window = max_failures, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def blocked(self, key: str) -> bool:
        q = self.hits[key]
        while q and q[0] < time.monotonic() - self.window:
            q.popleft()
        return len(q) >= self.max

    def fail(self, key: str):
        self.hits[key].append(time.monotonic())

    def clear(self, key: str):
        self.hits.pop(key, None)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def get_session(request: Request) -> dict | None:
    st = request.app.state.core
    tok = request.cookies.get(COOKIE)
    if not tok or len(tok) > 100:
        return None
    s = st.db.one("SELECT * FROM sesiones WHERE token_hash=?", (token_hash(tok),))
    now = time.time()
    if not s or s["expira"] < now or s["ultimo_uso"] < now - st.cfg.session_idle_minutes * 60:
        if s:
            st.db.execute("DELETE FROM sesiones WHERE token_hash=?", (s["token_hash"],))
        return None
    if now - s["ultimo_uso"] > 30:      # evita escribir en cada petición
        st.db.execute("UPDATE sesiones SET ultimo_uso=? WHERE token_hash=?", (now, s["token_hash"]))
    return s


def require_user(request: Request) -> dict:
    s = get_session(request)
    if s is None:
        raise HTTPException(401, "Sesión no iniciada o expirada")
    request.state.user = s
    return s


def _check_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in request.app.state.core.cfg.allowed_origins:
        raise HTTPException(403, "Origen no permitido")


def require_csrf(request: Request, s: dict = Depends(require_user)) -> dict:
    _check_origin(request)
    if not hmac.compare_digest(request.headers.get("x-csrf-token", "").encode(), s["csrf"].encode()):
        raise HTTPException(403, "Token CSRF inválido")
    return s


def require_admin(s: dict = Depends(require_csrf)) -> dict:
    if s["rol"] != "admin":
        raise HTTPException(403, "Acción reservada al rol administrador")
    return s
