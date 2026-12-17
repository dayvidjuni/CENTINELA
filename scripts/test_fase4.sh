#!/usr/bin/env bash
# Pruebas obligatorias de la fase 4 (controlador OS-Ken + OpenFlow 1.3) sobre la red REAL.
#   scripts/test_fase4.sh            → pruebas 1-8 y 10
#   scripts/test_fase4.sh --reboot   → además la prueba 9 (reinicia Lab-Centinela)
# Evidencias: evidence/phase4/NN_*.txt y evidence/phase4/resumen_pruebas.txt
set -uo pipefail
source "$(dirname "$0")/lib.sh"
EV="$ROOT/evidence/phase4"; mkdir -p "$EV"
C=lab-centinela; V=lab-victima; K=lab-cliente
MAC_V=52:54:00:ce:01:14; MAC_C=52:54:00:ce:02:1e
REBOOT=0; [[ "${1:-}" == "--reboot" ]] && REBOOT=1
RES=(); ok=0; ko=0
res() { # nombre condición(0/1) detalle
  if [[ $2 == 0 ]]; then pass "$1 — $3"; RES+=("PASA  | $1 | $3"); ok=$((ok+1))
  else nopass "$1 — $3"; RES+=("FALLA | $1 | $3"); ko=$((ko+1)); fi
}
api() { vm $C "curl -s --max-time 3 http://127.0.0.1:8080$1"; }
flows() { vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp'; }
npk() { # paquetes del flujo src→dst
  flows | grep "dl_src=$1,dl_dst=$2" | grep -o 'n_packets=[0-9]*' | head -1 | cut -d= -f2; }
save() { sed 's/\x1b\[[0-9;]*m//g' > "$EV/$1"; }

log "Esperando a que el controlador esté conectado (p. ej. tras otra batería de pruebas)"
for _ in $(seq 30); do [[ "$(vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller')" == true ]] && break; sleep 1; done

log "1. Conexión del switch al controlador"
{ echo "# $(date -Is)"; vm $C 'systemctl status centinela-controller --no-pager | head -12';
  vm $C 'sudo ovs-vsctl --columns=target,is_connected,role,status list Controller'; echo "## API /v1/switches"; api /v1/switches | jq .; } | save 01_conexion_switch.txt
conn=$(vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller')
apic=$(api /v1/switches | jq -r '.switches[0].connected')
res "1 Conexión switch↔controlador" "$([[ $conn == true && $apic == true ]]; echo $?)" "OVS is_connected=$conn, API connected=$apic"

log "2. Negociación OpenFlow 1.3"
{ echo "# $(date -Is)"; vm $C 'sudo ovs-vsctl get Bridge br-exp protocols; sudo ovs-ofctl -O OpenFlow13 show br-exp | head -3';
  echo "## Intento con OpenFlow 1.0 (debe ser rechazado: el bridge solo admite 1.3)"; vm $C 'sudo ovs-ofctl -O OpenFlow10 show br-exp 2>&1 | head -2';
  echo "## Registro del controlador"; vm $C 'sudo journalctl -u centinela-controller --no-pager -o cat | grep -m3 "negoció"'; api /v1/switches | jq '.switches[0] | {dpid, ofp_version, n_tables}'; } | save 02_negociacion_of13.txt
ver=$(api /v1/switches | jq -r '.switches[0].ofp_version')
of10=$(vm $C 'sudo ovs-ofctl -O OpenFlow10 show br-exp >/dev/null 2>&1; echo $?')
res "2 Negociación OpenFlow 1.3" "$([[ $ver == 4 && $of10 != 0 ]]; echo $?)" "ofp_version=0x0$ver (1.3); OpenFlow 1.0 rechazado"

log "3. Conectividad experimental Cliente↔Víctima"
vm $K 'sudo ip neigh flush dev exp0'; vm $V 'sudo ip neigh flush dev exp0'
{ echo "# $(date -Is)"; echo "## Cliente → Víctima"; vm $K 'ping -c10 -i0.2 10.10.0.10'; echo "## Víctima → Cliente"; vm $V 'ping -c10 -i0.2 10.10.0.20';
  echo "## Cliente → Centinela (10.10.0.1, puerto LOCAL de br-exp)"; vm $K 'ping -c3 -i0.2 10.10.0.1';
  echo "## TCP: Cliente → Víctima:80 (Nginx)"; vm $K 'curl -s -o /dev/null -w "HTTP %{http_code} en %{time_total}s\n" http://10.10.0.10/'; } | save 03_conectividad.txt
l1=$(sed -n '/## Cliente → Víctima/,/## Víctima → Cliente/p' "$EV/03_conectividad.txt" | grep -o '[0-9]*% packet loss' | head -1)
l2=$(sed -n '/## Víctima → Cliente/,/## Cliente → Centinela/p' "$EV/03_conectividad.txt" | grep -o '[0-9]*% packet loss' | head -1)
http=$(grep -o 'HTTP [0-9]*' "$EV/03_conectividad.txt")
res "3 Conectividad Cliente↔Víctima" "$([[ $l1 == '0% packet loss' && $l2 == '0% packet loss' && $http == 'HTTP 200' ]]; echo $?)" "ICMP ida $l1, vuelta $l2; $http"

log "4. Aprendizaje MAC"
api /v1/macs | jq . | save 04_aprendizaje_mac.txt
pv=$(api /v1/macs | jq -r ".mac_table[][\"$MAC_V\"].port")
pc=$(api /v1/macs | jq -r ".mac_table[][\"$MAC_C\"].port")
res "4 Aprendizaje MAC" "$([[ $pv == 1 && $pc == 2 ]]; echo $?)" "Víctima $MAC_V→puerto $pv, Cliente $MAC_C→puerto $pc"

log "5. Instalación de flujos"
{ echo "# $(date -Is)"; flows; echo "## API /v1/flows"; api /v1/flows | jq .; } | save 05_flujos.txt
f1=$(flows | grep -c "cookie=0xce4710.*priority=10,in_port=2,dl_src=$MAC_C,dl_dst=$MAC_V.*actions=output:1")
f2=$(flows | grep -c "cookie=0xce4710.*priority=10,in_port=1,dl_src=$MAC_V,dl_dst=$MAC_C.*actions=output:2")
tm=$(flows | grep -c 'priority=0 actions=CONTROLLER:65535')
res "5 Instalación de flujos" "$([[ $f1 == 1 && $f2 == 1 && $tm == 1 ]]; echo $?)" "Cliente→Víctima=$f1, Víctima→Cliente=$f2, table-miss=$tm"

log "6. Incremento de contadores"
a=$(npk $MAC_C $MAC_V); pa=$(api /v1/ports | jq '.ports[][] | select(.port==2) | .rx_packets')
vm $K 'ping -c20 -i0.1 -q 10.10.0.10 >/dev/null'; sleep 6   # > stats_interval
b=$(npk $MAC_C $MAC_V); pb=$(api /v1/ports | jq '.ports[][] | select(.port==2) | .rx_packets')
{ echo "# $(date -Is)"; echo "Flujo Cliente→Víctima n_packets: antes=$a después=$b (se enviaron 20 pings)";
  echo "Puerto 2 (expc0) rx_packets vía API: antes=$pa después=$pb"; echo "## API /v1/ports"; api /v1/ports | jq .;
  echo "## API /v1/status"; api /v1/status | jq .; } | save 06_contadores.txt
res "6 Incremento de contadores" "$([[ -n $a && -n $b && $((b - a)) -ge 20 && $((pb - pa)) -ge 20 ]]; echo $?)" "flujo +$((b - a)) paquetes, puerto expc0 +$((pb - pa)) rx"

log "7. Aislamiento de la red de administración y acceso al controlador"
{ echo "# $(date -Is)"
  echo "## Víctima → Cliente por mgmt (192.168.150.30)"; vm $V 'ping -c2 -W1 192.168.150.30; echo rc=$?'
  echo "## Cliente → Víctima por mgmt (192.168.150.20)"; vm $K 'ping -c2 -W1 192.168.150.20; echo rc=$?'
  echo "## Cliente → OpenFlow de Centinela (mgmt y experimental)"; vm $K 'for ip in 192.168.150.10 10.10.0.1; do for p in 6653 8080; do nc -z -w2 $ip $p; echo "$ip:$p rc=$?"; done; done'
  echo "## Anfitrión → OpenFlow/API de Centinela"; for p in 6653 8080; do timeout 3 bash -c "</dev/tcp/192.168.150.10/$p" 2>/dev/null; echo "192.168.150.10:$p rc=$?"; done
  echo "## Puertos en escucha en Centinela"; vm $C 'sudo ss -ltn | grep -E ":(6653|8080)"'
  echo "## Contadores de la tabla nftables centinela_ctl"; vm $C 'sudo nft list table inet centinela_ctl'
  echo "## Rutas experimental ↔ administración: Cliente no tiene ruta a mgmt por exp0"; vm $K 'ip route get 10.10.0.10; ip route get 192.168.150.20'; } | save 07_aislamiento_mgmt.txt
iso=$(grep -c 'rc=1' "$EV/07_aislamiento_mgmt.txt")
reach=$(grep -E '(6653|8080) rc=0' "$EV/07_aislamiento_mgmt.txt" | wc -l)
res "7 Aislamiento administración/controlador" "$([[ $iso -ge 2 && $reach == 0 ]]; echo $?)" "Víctima↮Cliente por mgmt; 6653/8080 inaccesibles desde Cliente y anfitrión"

log "8. Comportamiento sin controlador y recuperación tras reiniciar"
vm $K 'ping -c3 -i0.2 -q 10.10.0.10 >/dev/null'   # flujo activo
{ echo "# $(date -Is)"
  echo "## Se detiene el controlador"; vm $C 'sudo systemctl stop centinela-controller'; sleep 7
  vm $C 'sudo ovs-vsctl --columns=is_connected list Controller'
  echo "## Flujos tras la desconexión (fail-mode secure los conserva)"; flows
  echo "## Tráfico de un par YA instalado (Cliente→Víctima, ARP en caché)"; vm $K 'ping -c3 -i0.2 10.10.0.10; echo rc=$?'
  echo "## Tráfico NUEVO sin flujo (Víctima→Centinela 10.10.0.1 con ARP vaciado)"; vm $V 'sudo ip neigh flush dev exp0; ping -c3 -W1 10.10.0.1; echo rc=$?'
  echo "## Se arranca de nuevo el controlador"; vm $C 'sudo systemctl start centinela-controller'
  for _ in $(seq 20); do vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller' | grep -q true && break; sleep 1; done
  vm $C 'sudo ovs-vsctl --columns=is_connected list Controller'
  echo "## Flujos tras reconectar (el controlador limpia y vuelve a aprender)"; flows
  echo "## Conectividad tras la recuperación"; vm $V 'ping -c3 -i0.2 10.10.0.1; echo rc=$?'; vm $K 'ping -c5 -i0.2 10.10.0.10; echo rc=$?'
  echo "## Eventos del controlador"; vm $C 'sudo tail -n 12 /var/log/centinela/controller-events.jsonl' | jq -c '{ts,type,message}'; } | save 08_recuperacion_controlador.txt
f=$EV/08_recuperacion_controlador.txt
kept=$(sed -n '/Flujos tras la desconexión/,/Tráfico de un par/p' "$f" | grep -c 'priority=10')
oldok=$(sed -n '/par YA instalado/,/Tráfico NUEVO/p' "$f" | grep -c 'rc=0')
newko=$(sed -n '/Tráfico NUEVO/,/Se arranca/p' "$f" | grep -c 'rc=1')
recov=$(sed -n '/Conectividad tras la recuperación/,/Eventos/p' "$f" | grep -c 'rc=0')
res "8 Recuperación tras reiniciar el controlador" "$([[ $kept -ge 1 && $oldok == 1 && $newko == 1 && $recov == 2 ]]; echo $?)" "sin controlador: $kept flujos conservados, par existente OK, tráfico nuevo bloqueado; tras reinicio conectividad OK"

if ((REBOOT)); then
  log "9. Persistencia tras reiniciar Lab-Centinela"
  { echo "# $(date -Is)"; echo "## Reinicio de Lab-Centinela"; vm $C 'sudo systemctl reboot' || true; sleep 10
    vm_wait $C 240 && echo "SSH disponible tras el reinicio"
    for _ in $(seq 30); do vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller' 2>/dev/null | grep -q true && break; sleep 2; done
    vm $C 'uptime; systemd-analyze | head -1; systemctl is-enabled centinela-ovs centinela-controller; systemctl is-active centinela-ovs centinela-controller openvswitch-switch'
    vm $C 'sudo ovs-vsctl show; ip -br addr show br-exp; sudo ovs-vsctl --columns=name,select_all list Mirror'
    echo "## Conectividad tras el reinicio"; vm $K 'sudo ip neigh flush dev exp0; ping -c5 -i0.2 10.10.0.10; echo rc=$?'
    echo "## Flujos"; flows; } | save 09_persistencia_reinicio.txt
  f=$EV/09_persistencia_reinicio.txt
  act=$(grep -c '^active$' "$f"); pr=$(grep -c 'rc=0' "$f"); ip=$(grep -c '10.10.0.1/24' "$f")
  res "9 Persistencia tras reinicio de Lab-Centinela" "$([[ $act -ge 3 && $pr == 1 && $ip == 1 ]]; echo $?)" "servicios activos=$act/3, br-exp con IP, ping tras reinicio OK"
else
  RES+=("OMITIDA | 9 Persistencia tras reinicio | ejecutar con --reboot")
fi

log "10. Funcionamiento sin Internet"
{ echo "# $(date -Is)"; echo "## Modo de la red de administración"; "$ROOT/scripts/lab_network_mode.sh" status
  for h in $C $V $K; do echo "## $h"; vm $h 'timeout 5 curl -sI https://archive.ubuntu.com >/dev/null; echo "acceso a Internet rc=$?"; timeout 3 ping -c1 -W2 1.1.1.1 >/dev/null; echo "ping 1.1.1.1 rc=$?"'; done
  echo "## Conectividad experimental en esas condiciones"; vm $K 'ping -c3 -i0.2 10.10.0.10; echo rc=$?'; } | save 10_sin_internet.txt
f=$EV/10_sin_internet.txt
noint=$(grep -cE '(Internet|1.1.1.1) rc=[1-9]' "$f"); expok=$(tail -3 "$f" | grep -c 'rc=0')
res "10 Funcionamiento sin Internet" "$([[ $(grep -c offline "$f") -ge 1 && $noint == 6 && $expok == 1 ]]; echo $?)" "mgmt aislada, 3 VMs sin Internet, red experimental operativa"

{ echo "# Resumen pruebas fase 4 — $(date -Is)"; printf '%s\n' "${RES[@]}"; echo "Total: $ok pasan, $ko fallan"; } | tee "$EV/resumen_pruebas.txt"
((ko == 0))
