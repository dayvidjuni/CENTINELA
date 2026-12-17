#!/usr/bin/env bash
# Copia (idempotente) los recursos offline necesarios a /opt/centinela/offline dentro de cada VM.
# Solo usa la red de administración; no requiere Internet.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT/offline"
SSH=(ssh -F "$ROOT/infrastructure/ssh_config" -o BatchMode=yes)

push() { # host rutas...
  local h=$1; shift
  "${SSH[@]}" "$h" 'sudo mkdir -p /opt/centinela/offline && sudo chown -R centinela: /opt/centinela'
  tar -cf - "$@" | "${SSH[@]}" "$h" 'tar -xf - -C /opt/centinela/offline'
  echo "[$h] $("${SSH[@]}" "$h" 'du -sh /opt/centinela/offline | cut -f1') en /opt/centinela/offline"
}

[[ "${1:-}" == "--skip-centinela" ]] || push lab-centinela wheels/controller wheels/api rules checksums
push lab-victima   wheels/api
push lab-cliente   wheels/api
