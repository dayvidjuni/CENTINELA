#!/usr/bin/env bash
# Copia los .deb cacheados en cada VM a offline/deb/vm/ y genera un repositorio APT local
# (offline/deb/vm/repo con Packages.gz) reutilizable para reinstalar las VMs sin Internet.
# Opcional: EXTRA_<ROL>="paq1 paq2" descarga (sin instalar) paquetes adicionales en esa VM.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SSH=(ssh -F "$ROOT/infrastructure/ssh_config")
REPO="$ROOT/offline/deb/vm/repo"; mkdir -p "$REPO"

declare -A EXTRA=(
  [centinela]="${EXTRA_CENTINELA:-}"
  [victima]="${EXTRA_VICTIMA:-}"
  [cliente]="${EXTRA_CLIENTE:-nmap}"   # nmap: escaneo benigno controlado contra la propia Víctima
)

for pair in centinela:lab-centinela victima:lab-victima cliente:lab-cliente; do
  role=${pair%%:*}; host=${pair##*:}
  if ! "${SSH[@]}" "$host" 'cloud-init status 2>/dev/null | grep -q done'; then
    echo "[$role] cloud-init no ha terminado: se omite"; continue
  fi
  if [[ -n "${EXTRA[$role]}" ]]; then
    "${SSH[@]}" "$host" "sudo apt-get install -y -q --download-only ${EXTRA[$role]} >/dev/null"
  fi
  mkdir -p "$ROOT/offline/deb/vm/$role"
  "${SSH[@]}" "$host" "dpkg-query -W -f='\${Package}=\${Version}\n' | sort" > "$ROOT/offline/deb/vm/$role/installed.txt"
  "${SSH[@]}" "$host" 'cd /var/cache/apt/archives && tar -cf - *.deb' | tar -xf - -C "$ROOT/offline/deb/vm/$role"
  echo "[$role] $(ls "$ROOT/offline/deb/vm/$role"/*.deb | wc -l) .deb"
done

# Repositorio plano unificado (enlaces duros, sin duplicar espacio)
find "$ROOT/offline/deb/vm" -mindepth 2 -maxdepth 2 -name '*.deb' -not -path "$REPO/*" -exec ln -f {} "$REPO/" \;
(cd "$REPO" && dpkg-scanpackages --multiversion . /dev/null 2>/dev/null | gzip -9c > Packages.gz)
echo "[repo] $(ls "$REPO"/*.deb | wc -l) paquetes únicos, $(du -sh "$REPO" | cut -f1)"
