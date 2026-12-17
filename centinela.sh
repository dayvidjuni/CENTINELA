#!/usr/bin/env bash
# CENTINELA — control central del laboratorio.
#
#   ./centinela.sh iniciar [--abrir]   enciende y verifica TODO (idempotente: se puede repetir)
#   ./centinela.sh estado              resumen del laboratorio
#   ./centinela.sh abrir               abre el dashboard (y el portal) en Firefox
#   ./centinela.sh demo [--paso-a-paso] demostración de seguridad en la terminal
#   ./centinela.sh detener             cierra túneles y apaga ordenadamente las 3 VMs
#   ./centinela.sh ayuda
#
# Solo actúa sobre los recursos del proyecto (Lab-Centinela, Lab-Victima, Lab-Cliente y sus redes).
# Nunca apaga el anfitrión ni toca otras máquinas. Sin Internet: la red de gestión sigue aislada.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
source "$ROOT/scripts/lib.sh"
source "$ROOT/infrastructure/lab.env"
V="env LC_ALL=C virsh -c $LIBVIRT_URI"
B=$'\e[1m'; G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; N=$'\e[0m'
ok()   { printf '  %s✔%s %s\n' "$G" "$N" "$*"; }
mal()  { printf '  %s✘%s %s\n' "$R" "$N" "$*"; FALLOS=$((FALLOS + 1)); }
aviso(){ printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
titulo(){ printf '\n%s%s%s\n' "$B" "$*" "$N"; }
FALLOS=0
VMS_ORDEN=(Lab-Centinela Lab-Victima Lab-Cliente)
host_de() { case $1 in Lab-Centinela) echo lab-centinela ;; Lab-Victima) echo lab-victima ;; Lab-Cliente) echo lab-cliente ;; esac; }

# espera <segundos> <descripción> <comando…> — sondeo con tiempo máximo (sin esperas fijas)
espera() {
  local t=$1 d=$2; shift 2
  local fin=$((SECONDS + t))
  while ((SECONDS < fin)); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  return 1
}
ssh_ok() { ssh -F "$SSH_CFG" -o BatchMode=yes -o ConnectTimeout=3 "$1" true; }
activo() { vm "$1" "systemctl is-active --quiet $2"; }
asegurar_servicio() {   # host servicio [segundos]
  local h=$1 s=$2 t=${3:-40}
  if activo "$h" "$s"; then ok "$s ($h)"; return 0; fi
  aviso "$s en $h no estaba activo: reiniciándolo"
  vm "$h" "sudo systemctl restart $s" >/dev/null 2>&1
  if espera "$t" "$s" activo "$h" "$s"; then ok "$s ($h) recuperado"; else mal "$s ($h) no arranca: ssh -F infrastructure/ssh_config $h 'journalctl -u $s -n 30'"; fi
}

iniciar() {
  local abrir=${1:-}
  titulo "1. Libvirt"
  if $V version >/dev/null 2>&1; then ok "libvirt accesible ($LIBVIRT_URI)"; else mal "libvirt no responde"; return 1; fi

  titulo "2. Redes virtuales"
  for n in "$MGMT_NET" "$EXPV_NET" "$EXPC_NET"; do
    if ! $V net-info "$n" >/dev/null 2>&1; then mal "la red $n no existe (infrastructure/01_networks.sh --offline)"; continue; fi
    [[ "$($V net-info "$n")" =~ Active:[[:space:]]+yes ]] || $V net-start "$n" >/dev/null
    ok "$n activa"
  done
  [[ "$("$ROOT/scripts/lab_network_mode.sh" status)" == *offline* ]] && ok "red de gestión aislada (sin Internet)" || aviso "la red de gestión tiene NAT (scripts/lab_network_mode.sh offline)"

  titulo "3. Máquinas virtuales"
  for n in "${VMS_ORDEN[@]}"; do
    st=$($V domstate "$n" 2>/dev/null)
    case "$st" in
      running) ok "$n ya encendida" ;;
      "shut off"|crashed) $V start "$n" >/dev/null && ok "$n encendiéndose" || mal "$n no arranca" ;;
      paused) $V resume "$n" >/dev/null && ok "$n reanudada" ;;
      *) mal "$n en estado «$st»" ;;
    esac
  done

  titulo "4. Acceso SSH (red de gestión)"
  for n in "${VMS_ORDEN[@]}"; do
    h=$(host_de "$n")
    if espera 180 "ssh $h" ssh_ok "$h"; then ok "$h accesible"; else mal "$h sin SSH tras 180 s"; fi
  done
  "$ROOT/scripts/sync_clocks.sh" >/dev/null 2>&1 && ok "relojes de las VMs sincronizados con el anfitrión"

  titulo "5-9. Servicios de Lab-Centinela"
  asegurar_servicio lab-centinela openvswitch-switch
  asegurar_servicio lab-centinela centinela-ovs
  asegurar_servicio lab-centinela centinela-controller
  if espera 40 "switch" bash -c "source '$ROOT/scripts/lib.sh'; [[ \$(vm lab-centinela 'sudo ovs-vsctl --bare --columns=is_connected list Controller') == true ]]"; then
    ok "switch br-exp conectado al controlador OS-Ken (OpenFlow 1.3)"; else mal "el switch no se conecta al controlador"; fi
  asegurar_servicio lab-centinela centinela-suricata 90
  if espera 90 "suricata" vm lab-centinela 'sudo suricatasc -c uptime /run/suricata-centinela/command.socket'; then ok "Suricata analizando mon0"; else mal "Suricata no responde"; fi
  asegurar_servicio lab-centinela centinela-alerts
  asegurar_servicio lab-centinela centinela-api
  espera 30 "api" vm lab-centinela 'curl -sf http://127.0.0.1:8090/api/salud' && ok "API REST respondiendo" || mal "API sin respuesta"

  titulo "10. Portal académico y agentes"
  for s in mysql portal-academico nginx centinela-agent; do asegurar_servicio lab-victima $s; done
  asegurar_servicio lab-cliente centinela-agent
  if espera 30 "portal" vm lab-cliente 'curl -sf --max-time 3 http://10.10.0.10/api/health'; then ok "Lab-Cliente accede al portal por la red experimental"
  else
    q=$(vm lab-centinela 'curl -s http://127.0.0.1:8080/v1/quarantines' | jq '.active|length')
    [[ $q != 0 ]] && aviso "Lab-Cliente está en cuarentena ahora mismo; se recuperará sola" || mal "el portal no responde desde Lab-Cliente"
  fi

  titulo "11-12. Accesos locales"
  "$ROOT/scripts/dashboard.sh" start >/dev/null 2>&1
  espera 15 "dashboard" curl -sf --max-time 3 http://127.0.0.1:8090/api/salud && ok "dashboard → http://127.0.0.1:8090/" || mal "dashboard no accesible en 127.0.0.1:8090"
  "$ROOT/scripts/portal_tunnel.sh" start >/dev/null 2>&1
  espera 15 "portal" curl -sf --max-time 3 http://127.0.0.1:8088/api/health && ok "portal académico → http://127.0.0.1:8088/" || aviso "portal no accesible por el túnel (¿cuarentena activa?)"

  titulo "Resultado"
  if ((FALLOS == 0)); then printf '  %sCENTINELA listo.%s Usuario: admin · contraseña: ./centinela.sh credenciales\n' "$G$B" "$N"
  else printf '  %s%d comprobaciones con problemas (ver arriba).%s\n' "$R$B" "$FALLOS" "$N"; fi
  [[ $abrir == --abrir ]] && abrir_navegador
  return $((FALLOS > 0))
}

abrir_navegador() {
  "$ROOT/scripts/dashboard.sh" start >/dev/null 2>&1
  "$ROOT/scripts/portal_tunnel.sh" start >/dev/null 2>&1
  (firefox --new-window "http://127.0.0.1:8090/" "http://127.0.0.1:8088/" >/dev/null 2>&1 &)
  echo "Abriendo Firefox: dashboard (127.0.0.1:8090) y portal (127.0.0.1:8088)"
}

estado() {
  titulo "Máquinas virtuales"
  for n in "${VMS_ORDEN[@]}"; do printf '  %-14s %s\n' "$n" "$($V domstate "$n" 2>/dev/null)"; done
  titulo "Red de gestión"; echo "  $("$ROOT/scripts/lab_network_mode.sh" status)"
  titulo "Servicios"
  vm lab-centinela 'for s in openvswitch-switch centinela-ovs centinela-controller centinela-suricata centinela-alerts centinela-api; do printf "  %-22s %-9s lab-centinela\n" $s $(systemctl is-active $s); done' 2>/dev/null || echo "  lab-centinela sin acceso"
  vm lab-victima 'for s in mysql portal-academico nginx centinela-agent; do printf "  %-22s %-9s lab-victima\n" $s $(systemctl is-active $s); done' 2>/dev/null || echo "  lab-victima sin acceso"
  vm lab-cliente 'printf "  %-22s %-9s lab-cliente\n" centinela-agent $(systemctl is-active centinela-agent)' 2>/dev/null || echo "  lab-cliente sin acceso"
  titulo "Red SDN"
  vm lab-centinela 'echo "  switch conectado: $(sudo ovs-vsctl --bare --columns=is_connected list Controller) · cuarentenas activas: $(curl -s http://127.0.0.1:8080/v1/quarantines | jq ".active|length")"' 2>/dev/null
  titulo "Accesos"
  curl -sf --max-time 3 http://127.0.0.1:8090/api/salud >/dev/null && echo "  dashboard  http://127.0.0.1:8090/  ✔" || echo "  dashboard  inactivo (./centinela.sh iniciar)"
  curl -sf --max-time 3 http://127.0.0.1:8088/api/health >/dev/null && echo "  portal     http://127.0.0.1:8088/  ✔" || echo "  portal     inactivo (./centinela.sh iniciar)"
}

detener() {
  titulo "Cerrando accesos locales"
  "$ROOT/scripts/dashboard.sh" stop; "$ROOT/scripts/portal_tunnel.sh" stop
  titulo "Apagado ordenado (Cliente → Víctima → Centinela)"
  for n in Lab-Cliente Lab-Victima Lab-Centinela; do
    [[ "$($V domstate "$n" 2>/dev/null)" == running ]] || { ok "$n ya apagada"; continue; }
    $V shutdown "$n" >/dev/null
    if espera 120 "$n" bash -c "[[ \$($V domstate $n) == 'shut off' ]]"; then ok "$n apagada (datos preservados)"
    else mal "$n no se apagó en 120 s; no se fuerza. Reintente: virsh -c qemu:///system shutdown $n"; fi
  done
  echo "  Las redes y discos del laboratorio se conservan. Para volver: ./centinela.sh iniciar"
}

ayuda() { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; }

case "${1:-ayuda}" in
  iniciar) iniciar "${2:-}" ;;
  estado) estado ;;
  abrir) abrir_navegador ;;
  demo) shift; "$ROOT/scripts/demo_seguridad.sh" "$@" ;;
  detener) detener ;;
  credenciales) "$ROOT/scripts/dashboard.sh" credenciales ;;
  ayuda|-h|--help) ayuda ;;
  *) echo "Orden desconocida: $1"; ayuda; exit 2 ;;
esac
