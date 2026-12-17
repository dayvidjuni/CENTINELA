"""Validación y normalización de eventos EVE de Suricata a alertas de CENTINELA.

Nunca se copian cuerpos, cookies, cabeceras ni payloads: solo metadatos de red y la ruta HTTP
sin parámetros (la consulta ?a=b puede contener datos personales).
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from datetime import datetime, timezone

SEVERITY_BY_SURICATA = {1: "alta", 2: "media", 3: "baja", 4: "baja"}


class InvalidEvent(ValueError):
    pass


def parse_suricata_ts(s: str) -> datetime:
    """'2026-12-16T10:35:04.781806-0500' → datetime UTC."""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(timezone.utc)
    except (TypeError, ValueError) as exc:
        raise InvalidEvent(f"timestamp inválido: {s!r}") from exc


def _ip(v, campo: str) -> str:
    try:
        return str(ipaddress.ip_address(v))
    except (TypeError, ValueError) as exc:
        raise InvalidEvent(f"{campo} inválida: {v!r}") from exc


def _port(v) -> int | None:
    if v is None:
        return None
    if not isinstance(v, int) or not 0 <= v <= 65535:
        raise InvalidEvent(f"puerto inválido: {v!r}")
    return v


@dataclass
class NormalizedAlert:
    event_ts: datetime
    src_ip: str
    dest_ip: str
    src_port: int | None
    dest_port: int | None
    proto: str
    app_proto: str | None
    src_mac: str | None
    dest_mac: str | None
    flow_id: int | None
    community_id: str | None
    sid: int
    gid: int
    rev: int
    signature: str
    suricata_category: str
    suricata_severity: int
    categoria: str
    severidad: str
    politica: str
    http_host: str | None = None
    http_path: str | None = None
    extra: dict = field(default_factory=dict)


def normalize_alert(ev: dict, rules: dict, default_policy: str = "observacion") -> NormalizedAlert:
    if not isinstance(ev, dict) or ev.get("event_type") != "alert":
        raise InvalidEvent("no es un evento de alerta")
    a = ev.get("alert")
    if not isinstance(a, dict):
        raise InvalidEvent("falta el objeto 'alert'")
    try:
        sid, gid, rev = int(a["signature_id"]), int(a.get("gid", 1)), int(a.get("rev", 0))
        sev = int(a.get("severity", 3))
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidEvent("identificador de regla inválido") from exc
    signature = str(a.get("signature", ""))[:300]
    if not signature:
        raise InvalidEvent("firma vacía")
    ether = ev.get("ether") if isinstance(ev.get("ether"), dict) else {}
    http = ev.get("http") if isinstance(ev.get("http"), dict) else {}
    url = http.get("url")
    rule = rules.get(sid)
    if rule:
        categoria, severidad, politica = rule["categoria"], rule["severidad"], rule["politica"]
    else:
        categoria = str(a.get("category") or "Sin categoría")[:120]
        severidad = SEVERITY_BY_SURICATA.get(sev, "baja")
        politica = default_policy
    return NormalizedAlert(
        event_ts=parse_suricata_ts(ev.get("timestamp")),
        src_ip=_ip(ev.get("src_ip"), "src_ip"), dest_ip=_ip(ev.get("dest_ip"), "dest_ip"),
        src_port=_port(ev.get("src_port")), dest_port=_port(ev.get("dest_port")),
        proto=str(ev.get("proto", "?"))[:10], app_proto=ev.get("app_proto"),
        src_mac=(ether.get("src_mac") or None), dest_mac=(ether.get("dest_mac") or None),
        flow_id=ev.get("flow_id") if isinstance(ev.get("flow_id"), int) else None,
        community_id=ev.get("community_id"),
        sid=sid, gid=gid, rev=rev, signature=signature,
        suricata_category=str(a.get("category") or "")[:120], suricata_severity=sev,
        categoria=categoria, severidad=severidad, politica=politica,
        http_host=str(http["hostname"])[:120] if http.get("hostname") else None,
        http_path=str(url).split("?", 1)[0][:200] if url else None,
    )
