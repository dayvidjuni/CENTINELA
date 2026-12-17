#!/usr/bin/env bash
# ÚNICO script del proyecto que requiere privilegios en el ANFITRIÓN.
# Revísalo antes de ejecutarlo:   sudo bash scripts/host_sudo_install.sh
# Qué hace: instala los .deb ya descargados en offline/deb/host (actualmente: jq, libjq1, libonig5).
# Qué NO hace: no actualiza el sistema, no toca sudoers, ni interfaces, ni arranque, ni kernel.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta: sudo bash $0"; exit 1; }
DIR="$(cd "$(dirname "$0")/.." && pwd)/offline/deb/host"
shopt -s nullglob; debs=("$DIR"/*.deb)
((${#debs[@]})) || { echo "No hay .deb pendientes en $DIR"; exit 0; }
echo "Se instalarán (sin descargar nada):"; printf '  %s\n' "${debs[@]##*/}"
apt-get install -y "${debs[@]}"
dpkg-query -W jq
