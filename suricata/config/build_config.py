#!/usr/bin/env python3
"""Genera /etc/suricata/centinela.yaml a partir del suricata.yaml de la distribución.

Se parte del fichero original de Suricata 7.0.3 (Ubuntu) y solo se cambian las claves que
necesita CENTINELA; así la configuración es reproducible y coherente con la versión instalada.

  build_config.py <suricata.yaml original> <salida>
"""
import sys

import yaml

src, dst = sys.argv[1], sys.argv[2]
with open(src, encoding="utf-8") as fh:
    cfg = yaml.safe_load(fh)

# --- Red monitorizada: solo la red experimental
cfg["vars"]["address-groups"]["HOME_NET"] = "[10.10.0.0/24]"
cfg["vars"]["address-groups"]["EXTERNAL_NET"] = "!$HOME_NET"

# --- Rutas propias (no se mezclan con la instancia por defecto)
cfg["default-log-dir"] = "/var/log/suricata/centinela/"
cfg["default-rule-path"] = "/etc/suricata/rules/centinela"
cfg["rule-files"] = ["local.rules", "et-observacion.rules"]

# --- Captura pasiva SOLO en mon0 (destino del espejo OVS mon-exp)
cfg["af-packet"] = [
    {"interface": "mon0", "cluster-id": 99, "cluster-type": "cluster_flow", "defrag": True,
     "threads": 1, "use-mmap": True, "tpacket-v3": True, "ring-size": 2048,
     # virtio/OVS delegan el cálculo de checksums: sin esto Suricata descartaría flujos válidos
     "checksum-checks": "no"},
]
cfg["runmode"] = "workers"
cfg["max-pending-packets"] = 1024

# --- Salidas: solo EVE JSON (sin payloads, sin cuerpos HTTP, sin paquetes)
cfg["outputs"] = [
    {"eve-log": {
        "enabled": True, "filetype": "regular", "filename": "eve.json",
        "community-id": True, "ethernet": True,
        "types": [
            {"alert": {"payload": False, "payload-printable": False, "packet": False,
                       "http-body": False, "http-body-printable": False,
                       "tagged-packets": False, "metadata": True}},
            {"http": {"extended": False}},
            {"stats": {"totals": True, "threads": False, "deltas": False}},
        ],
    }},
]
cfg["stats"] = {"enabled": True, "interval": 30}

# --- Registro propio del motor
cfg["logging"]["outputs"] = [
    {"console": {"enabled": False}},
    {"file": {"enabled": True, "level": "info", "filename": "suricata.log"}},
    {"syslog": {"enabled": False}},
]

# --- Socket de control para comprobar la salud del sensor (suricatasc)
cfg["unix-command"] = {"enabled": True, "filename": "/run/suricata-centinela/command.socket"}

# --- Control de recursos (laboratorio pequeño)
cfg["detect"]["profile"] = "low"
cfg["stream"]["memcap"] = "64mb"
cfg["stream"]["checksum-validation"] = False
cfg["stream"]["reassembly"]["memcap"] = "128mb"
cfg["flow"]["memcap"] = "64mb"
cfg["defrag"]["memcap"] = "16mb"

# --- Privacidad: no se inspeccionan ni guardan cuerpos HTTP (p. ej. logins)
http = cfg["app-layer"]["protocols"]["http"]["libhtp"]["default-config"]
http["request-body-limit"] = 0
http["response-body-limit"] = 0

with open(dst, "w", encoding="utf-8") as fh:
    fh.write("%YAML 1.1\n---\n# Generado por CENTINELA (suricata/config/build_config.py). No editar a mano.\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, default_flow_style=False, allow_unicode=True)
print(f"configuración escrita en {dst}")
