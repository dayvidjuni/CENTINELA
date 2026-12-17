#!/usr/bin/env bash
# Pruebas de la fase 3: br-exp correcto y, SIN controlador, sin conectividad experimental.
# Detiene temporalmente centinela-controller (si existe) y lo restaura al final.
#   scripts/test_fase3.sh   → evidencia en evidence/phase3/02_fail_secure_sin_controlador.txt
set -uo pipefail
source "$(dirname "$0")/lib.sh"
OUT="$ROOT/evidence/phase3/02_fail_secure_sin_controlador.txt"
C=lab-centinela; ok=0; ko=0
chk() { if eval "$2"; then pass "$1"; ok=$((ok+1)); else nopass "$1"; ko=$((ko+1)); fi; }

had_ctl=$(vm $C 'systemctl is-active centinela-controller 2>/dev/null' || true)
{
echo "# Fase 3 — br-exp sin controlador (fail-mode secure) — $(date -Is)"
[[ $had_ctl == active ]] && { echo "(se detiene centinela-controller durante la prueba)"; vm $C 'sudo systemctl stop centinela-controller'; }
# Esperar a que OVS registre la desconexión (is_connected se actualiza con retardo)
for _ in $(seq 20); do [[ "$(vm $C 'sudo ovs-vsctl --bare --columns=is_connected list Controller')" == false ]] && break; sleep 1; done
# Borrar flujos para partir del estado 'sin controlador y sin flujos'
vm $C 'sudo ovs-ofctl -O OpenFlow13 del-flows br-exp'

echo "## Configuración OVS"
vm $C 'sudo ovs-vsctl show'
CFG=$(vm $C 'echo "failmode=$(sudo ovs-vsctl get-fail-mode br-exp)"; echo "protocols=$(sudo ovs-vsctl get Bridge br-exp protocols)";
  echo "inband=$(sudo ovs-vsctl get Bridge br-exp other-config:disable-in-band)";
  for i in expv0 expc0 mon0; do echo "ofport_$i=$(sudo ovs-vsctl get Interface $i ofport)"; done;
  echo "mirror_out=$(sudo ovs-vsctl --bare --columns=output_port find Mirror name=mon-exp | xargs -r sudo ovs-vsctl --bare --columns=name list Port)";
  echo "connected=$(sudo ovs-vsctl --bare --columns=is_connected list Controller)";
  echo "brip=$(ip -4 -br addr show br-exp | awk "{print \$3}")"; echo "listen6653=$(ss -ltn | grep -c :6653)"')
echo "$CFG"
echo "## ovs-ofctl -O OpenFlow13 show br-exp"; vm $C 'sudo ovs-ofctl -O OpenFlow13 show br-exp'
FLOWS=$(vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp --no-stats')
echo "## Tabla de flujos (vacía)"; echo "${FLOWS:-<sin flujos>}"
echo "## Ping Cliente 10.10.0.20 → Víctima 10.10.0.10"
P1=$(vm lab-cliente 'sudo ip neigh flush dev exp0; ping -c3 -W1 10.10.0.10; echo rc=$?'); echo "$P1"
echo "## Ping Víctima → Cliente"
P2=$(vm lab-victima 'sudo ip neigh flush dev exp0; ping -c3 -W1 10.10.0.20; echo rc=$?'); echo "$P2"
echo "## Ping Cliente → Centinela 10.10.0.1"
P3=$(vm lab-cliente 'ping -c2 -W1 10.10.0.1; echo rc=$?'); echo "$P3"
echo "## Contadores de puertos (rx crece en expc0/expv0, nada se reenvía)"
vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-ports br-exp'
echo "## Resultado"
chk "fail-mode secure" '[[ $CFG == *failmode=secure* ]]'
chk "solo OpenFlow13" '[[ $CFG == *"protocols=[OpenFlow13]"* ]]'
chk "in-band deshabilitado" '[[ $CFG == *inband=\"true\"* ]]'
chk "ofports fijos (expv0=1, expc0=2, mon0=10)" '[[ $CFG == *ofport_expv0=1* && $CFG == *ofport_expc0=2* && $CFG == *ofport_mon0=10* ]]'
chk "espejo mon-exp → mon0" '[[ $CFG == *mirror_out=mon0* ]]'
chk "br-exp con 10.10.0.1/24" '[[ $CFG == *brip=10.10.0.1/24* ]]'
chk "controlador desconectado" '[[ $CFG == *connected=false* ]]'
chk "tabla de flujos vacía" '[[ -z $FLOWS ]]'
chk "Cliente NO alcanza Víctima" '[[ $P1 == *rc=1* ]]'
chk "Víctima NO alcanza Cliente" '[[ $P2 == *rc=1* ]]'
chk "Cliente NO alcanza Centinela por br-exp" '[[ $P3 == *rc=1* ]]'
echo "Total: $ok pasan, $ko fallan"
[[ $had_ctl == active ]] && { vm $C 'sudo systemctl start centinela-controller'; echo "(centinela-controller restaurado)"; }
} 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | tee "$OUT"
grep -q 'Total: .* 0 fallan' "$OUT"
