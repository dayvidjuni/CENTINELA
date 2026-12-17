# Funciones comunes para los scripts del anfitrión (source scripts/lib.sh)
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSH_CFG="$ROOT/infrastructure/ssh_config"

# vm <host> <comando...>   → ejecuta en la VM por la red de administración
vm() { local h=$1; shift; ssh -F "$SSH_CFG" -o BatchMode=yes "$h" "$@"; }

# vm_push <host> <dir_destino> <rutas relativas a ROOT...>  → copia ficheros con tar
vm_push() {
  local h=$1 dst=$2; shift 2
  tar -C "$ROOT" -cf - "$@" | vm "$h" "mkdir -p '$dst' && tar -xf - -C '$dst'"
}

# vm_wait <host> [segundos]  → espera a que responda SSH
vm_wait() {
  local h=$1 t=${2:-180} i
  for ((i = 0; i < t; i += 3)); do vm "$h" true 2>/dev/null && return 0; sleep 3; done
  return 1
}

log()  { printf '\e[1;36m[%s]\e[0m %s\n' "$(date +%H:%M:%S)" "$*"; }
pass() { printf '  \e[32mPASA\e[0m  %s\n' "$*"; }
nopass() { printf '  \e[31mFALLA\e[0m %s\n' "$*"; }
