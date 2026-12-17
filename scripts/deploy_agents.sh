#!/usr/bin/env bash
# Despliega (idempotente) el agente ligero en Lab-Victima y Lab-Cliente. Sin Internet.
# El token compartido se genera una vez en infrastructure/secrets/agent.token (excluido de Git).
set -euo pipefail
source "$(dirname "$0")/lib.sh"
TOK="$ROOT/infrastructure/secrets/agent.token"
[[ -s $TOK ]] || { umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$TOK"; }

conf() {  # rol ip demo servicios…
  local rol=$1 ip=$2 demo=$3; shift 3
  jq -n --arg rol "$rol" --arg ip "$ip" --argjson demo "$demo" --args '{rol:$rol, escucha:$ip, puerto:9110,
    clientes_permitidos:["192.168.150.10"], token_file:"/etc/centinela/agent.token",
    interfaces:["mgmt0","exp0"], servicios:$ARGS.positional, demo_enabled:$demo}' "$@"
}
for spec in "lab-victima|victima|192.168.150.20|false|nginx mysql portal-academico centinela-agent ssh" \
            "lab-cliente|cliente|192.168.150.30|true|ssh centinela-agent"; do
  IFS='|' read -r h rol ip demo svcs <<<"$spec"
  log "Agente en $h ($rol)"
  conf "$rol" "$ip" "$demo" $svcs > /tmp/claude-agent-$h.json
  vm "$h" 'rm -rf /tmp/agent-deploy && mkdir -p /tmp/agent-deploy'
  vm_push "$h" /tmp/agent-deploy agent
  scp -q -F "$SSH_CFG" /tmp/claude-agent-$h.json "$h:/tmp/agent-deploy/agent.json"
  scp -q -F "$SSH_CFG" "$TOK" "$h:/tmp/agent-deploy/agent.token"
  rm -f /tmp/claude-agent-$h.json
  vm "$h" 'set -e; D=/tmp/agent-deploy
    id centinela-agent >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin centinela-agent
    sudo install -d -m 755 /opt/centinela/agent /etc/centinela
    sudo install -m 644 $D/agent/centinela_agent.py /opt/centinela/agent/
    sudo install -m 644 $D/agent.json /etc/centinela/agent.json
    sudo install -m 640 -o root -g centinela-agent $D/agent.token /etc/centinela/agent.token
    sudo install -m 644 $D/agent/agent-guard.nft /etc/centinela/agent-guard.nft
    sudo install -m 644 $D/agent/centinela-agent.service /etc/systemd/system/
    sudo systemctl daemon-reload; sudo systemctl enable centinela-agent >/dev/null 2>&1
    sudo systemctl restart centinela-agent; rm -rf $D; sleep 1
    echo "  centinela-agent: $(systemctl is-active centinela-agent) en $(ss -ltn | grep -o "[0-9.]*:9110")"'
done
