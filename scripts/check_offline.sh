#!/usr/bin/env bash
# Verifica de forma REAL si el proyecto puede continuar sin Internet.
# No descarga nada. Sale con código 1 si hay algún FALLO.
#   scripts/check_offline.sh [--no-vm]   (--no-vm omite las comprobaciones por SSH)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
source infrastructure/lab.env
OFF="$ROOT/offline"; CK="$OFF/checksums"
NODE_VERSION="v26.15.0"; IMG="ubuntu-24.04-server-cloudimg-amd64.img"
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
SSH=(ssh -F "$ROOT/infrastructure/ssh_config" -o BatchMode=yes)
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
NOVM=0; [[ "${1:-}" == "--no-vm" ]] && NOVM=1
ok=0; warn=0; fail=0; PENDING=()
OK()   { printf '  \e[32m[OK]\e[0m    %s\n' "$*"; ok=$((ok+1)); }
WARN() { printf '  \e[33m[AVISO]\e[0m %s\n' "$*"; warn=$((warn+1)); }
FAIL() { printf '  \e[31m[FALLO]\e[0m %s\n' "$*"; fail=$((fail+1)); }
sec()  { printf '\n\e[1m== %s\e[0m\n' "$*"; }

sec "1. Imagen Ubuntu"
if [[ -f "$OFF/images/$IMG" ]]; then
  (cd "$OFF/images" && grep " \*$IMG\$" "$CK/SHA256SUMS" | sed 's/\*//' | sha256sum -c --quiet - 2>/dev/null) \
    && OK "SHA256 coincide ($IMG)" || FAIL "SHA256 NO coincide"
  if [[ -f "$CK/ubuntu-cloudimg-signing-key.gpg" ]]; then
    gpg --no-default-keyring --keyring "$TMP/k.gpg" --import "$CK/ubuntu-cloudimg-signing-key.gpg" &>/dev/null
    LC_ALL=C gpgv --keyring "$TMP/k.gpg" "$CK/SHA256SUMS.gpg" "$CK/SHA256SUMS" &>/dev/null \
      && OK "Firma GPG de SHA256SUMS válida (clave local)" || FAIL "Firma GPG inválida"
  else WARN "Falta la clave GPG exportada"; fi
  [[ -w "$OFF/images/$IMG" ]] && WARN "La imagen original es escribible (debería ser solo lectura)" || OK "Imagen original en solo lectura"
else FAIL "No existe offline/images/$IMG"; PENDING+=("Imagen Ubuntu"); fi
$V vol-info --pool "$POOL_NAME" "$BASE_VOL" &>/dev/null && OK "Volumen base en pool libvirt '$POOL_NAME'" || WARN "Pool/volumen base no creado (infrastructure/02_storage.sh)"

sec "2. Paquetes del anfitrión"
miss=()
for p in cloud-image-utils qemu-utils virtinst libvirt-clients libvirt-daemon-system openvswitch-switch \
         python3-venv python3-pip curl wget git jq unzip genisoimage; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || miss+=("$p")
done
if ((${#miss[@]} == 0)); then OK "Todos los paquetes del anfitrión instalados"
else
  for p in "${miss[@]}"; do
    if ls "$OFF/deb/host/${p}_"*.deb &>/dev/null; then WARN "$p no instalado, pero su .deb está en offline/deb/host (scripts/host_sudo_install.sh)"
    else FAIL "$p no instalado ni descargado"; PENDING+=("deb anfitrión: $p"); fi
  done
fi

sec "3. Paquetes de las VMs (repositorio local)"
REPO="$OFF/deb/vm/repo"
if [[ -s "$REPO/Packages.gz" ]]; then OK "Repositorio APT local: $(ls "$REPO"/*.deb | wc -l) paquetes, $(du -sh "$REPO" | cut -f1)"
else FAIL "Falta offline/deb/vm/repo/Packages.gz (scripts/harvest_vm_debs.sh)"; fi
for role in centinela victima cliente; do
  inst="$OFF/deb/vm/$role/installed.txt"
  if [[ ! -s "$inst" ]]; then FAIL "[$role] sin inventario de paquetes (VM no aprovisionada o no cosechada)"; PENDING+=("Paquetes VM $role"); continue; fi
  m=()
  for p in $(cat cloud-init/packages/common.txt "cloud-init/packages/$role.txt"); do grep -q "^$p=" "$inst" || m+=("$p"); done
  ((${#m[@]})) && FAIL "[$role] paquetes no instalados: ${m[*]}" || OK "[$role] todos los paquetes del rol instalados ($(ls "$OFF/deb/vm/$role"/*.deb 2>/dev/null | wc -l) .deb guardados)"
done

sec "4. Dependencias Python (wheelhouse, --no-index)"
for pair in controller:controller api:backend; do
  n=${pair%%:*}; d=${pair##*:}
  if [[ ! -f "$d/requirements.lock" ]]; then FAIL "Falta $d/requirements.lock"; continue; fi
  /usr/bin/python3.12 -m venv "$TMP/v-$n" &>/dev/null
  if "$TMP/v-$n/bin/pip" install -q --dry-run --ignore-installed --no-index --find-links "$OFF/wheels/$n" -r "$d/requirements.lock" &>"$TMP/pip-$n.log"; then
    OK "wheels/$n resuelve $(grep -c '==' "$d/requirements.lock") paquetes sin Internet"
  else FAIL "wheels/$n incompleto: $(grep -m1 -i error "$TMP/pip-$n.log")"; PENDING+=("wheels $n"); fi
done

sec "5. Dependencias frontend"
NODE_TAR="$OFF/node/node-$NODE_VERSION-linux-x64.tar.xz"
[[ -f "$NODE_TAR" ]] && (cd "$OFF/node" && grep " ${NODE_TAR##*/}\$" "$CK/node-SHASUMS256.txt" | sha256sum -c --quiet - 2>/dev/null) \
  && OK "Node.js $NODE_VERSION verificado" || { FAIL "Node.js no disponible o corrupto"; PENDING+=("Node.js"); }
if [[ -x .tools/node/bin/node && -f frontend/package-lock.json ]]; then
  mkdir -p "$TMP/fe" && cp frontend/package.json frontend/package-lock.json "$TMP/fe/"
  if (cd "$TMP/fe" && PATH="$ROOT/.tools/node/bin:$PATH" npm ci --offline --ignore-scripts --cache "$OFF/npm/cache" \
        --no-audit --no-fund &>"$TMP/npm.log"); then OK "npm ci --offline funciona con la caché local"
  else FAIL "npm ci --offline falla: $(grep -m1 -i err "$TMP/npm.log")"; PENDING+=("caché npm"); fi
  grep -rqE 'fonts\.googleapis|unpkg\.com|cdn\.jsdelivr|cdnjs' frontend/src frontend/index.html 2>/dev/null \
    && FAIL "El frontend referencia CDN externas" || OK "Frontend sin CDN ni Google Fonts remotas"
else FAIL "Node local (.tools/node) o package-lock.json ausentes"; fi

sec "6. Reglas Suricata"
if [[ -f "$OFF/rules/emerging.rules.tar.gz" ]]; then
  (cd "$OFF/rules" && echo "$(cat emerging.rules.tar.gz.md5)  emerging.rules.tar.gz" | md5sum -c --quiet - 2>/dev/null) \
    && OK "ET Open 7.0.3: MD5 correcto, $(tar -tzf "$OFF/rules/emerging.rules.tar.gz" | grep -c '\.rules$') ficheros de reglas" \
    || FAIL "ET Open: MD5 incorrecto"
else FAIL "Faltan reglas ET Open"; PENDING+=("Reglas ET Open"); fi
ls suricata/rules/*.rules &>/dev/null && OK "Reglas locales del proyecto: $(cat suricata/rules/*.rules | grep -c '^alert')" \
  || WARN "Aún no hay reglas locales en suricata/rules/ (fase 6, no requiere Internet)"

sec "7. Máquinas virtuales y redes"
for e in "${VMS[@]}"; do
  IFS='|' read -r n h _ _ _ _ <<<"$e"
  st=$($V domstate "$n" 2>/dev/null) || { FAIL "$n no existe"; continue; }
  if [[ "$st" == running && $NOVM == 0 ]]; then
    ci=$("${SSH[@]}" "$h" 'cloud-init status 2>/dev/null' 2>/dev/null)
    [[ "$ci" == *done* ]] && OK "$n: en ejecución, cloud-init terminado" || WARN "$n: en ejecución, cloud-init='${ci:-sin respuesta SSH}'"
  else OK "$n: definida ($st)"; fi
done
for net in "$MGMT_NET" "$EXPV_NET" "$EXPC_NET"; do
  $V net-info "$net" &>/dev/null || { FAIL "Red $net no existe"; continue; }
  x=$($V net-dumpxml "$net")
  if [[ $net == "$MGMT_NET" ]]; then
    grep -q "<forward mode='nat'" <<<"$x" && WARN "$net en modo NAT (salida a Internet). Para la demo: infrastructure/01_networks.sh --offline" \
      || OK "$net aislada (sin NAT)"
  else
    grep -q '<forward' <<<"$x" && FAIL "$net tiene forward: la red experimental NO debe salir" || OK "$net aislada (L2, sin IP en anfitrión)"
  fi
done

sec "8. Recursos locales"
free_gb=$(df -BG --output=avail "$ROOT" | tail -1 | tr -dc 0-9)
((free_gb > 30)) && OK "Disco libre: ${free_gb} GiB" || WARN "Disco libre bajo: ${free_gb} GiB"
mem_gb=$(awk '/MemAvailable/{printf "%d", $2/1048576}' /proc/meminfo)
((mem_gb >= 6)) && OK "RAM disponible: ${mem_gb} GiB" || WARN "RAM disponible: ${mem_gb} GiB"
echo "  Tamaño offline/: $(du -sh "$OFF" | cut -f1)"

sec "9. Dependencias pendientes de Internet"
if ((${#PENDING[@]})); then for p in "${PENDING[@]}"; do echo "  - $p"; done; else echo "  Ninguna detectada."; fi

printf '\nResumen: %d OK, %d avisos, %d fallos\n' "$ok" "$warn" "$fail"
((fail == 0)) && echo "RESULTADO: preparado para continuar offline" || echo "RESULTADO: NO preparado para offline"
((fail == 0))
