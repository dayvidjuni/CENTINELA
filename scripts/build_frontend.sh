#!/usr/bin/env bash
# Compila el dashboard de CENTINELA SIN Internet (Node LTS local + caché npm local).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$ROOT/.tools/node/bin:$PATH"
cd "$ROOT/frontend"
[[ -d node_modules ]] || npm ci --offline --no-audit --no-fund
npm run build
echo "Dashboard compilado en frontend/dist ($(du -sh dist | cut -f1))"
