#!/usr/bin/env bash
# Environnement de développement : sites fictifs de test + API + frontend Vite.
# Les deux sites servis sur 127.0.0.1:8701 et 127.0.0.2:8702 sont des DONNÉES DE TEST
# clairement identifiées ; ils ne doivent jamais être utilisés en production.
set -euo pipefail
cd "$(dirname "$0")/.."
export COQORIKO_ENV=dev
export COQORIKO_DATA_DIR=${COQORIKO_DATA_DIR:-./data/dev}
export COQORIKO_ALLOW_PRIVATE_HOSTS=127.0.0.1:8701,127.0.0.2:8702
PY=.venv/bin/python

pids=()
cleanup() { kill "${pids[@]}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

(cd backend && ../$PY -m tests.fixtures.serve_fixtures) & pids+=($!)
sleep 1
$PY -m coqoriko migrate
if [ "${SKIP_CRAWL:-0}" != 1 ]; then
  $PY -m coqoriko crawl --seeds http://127.0.0.1:8701/ http://127.0.0.2:8702/
fi
$PY -m coqoriko serve --port 8080 & pids+=($!)
if command -v npm >/dev/null && [ "${NO_VITE:-0}" != 1 ]; then
  (cd frontend && npm run dev) & pids+=($!)
  echo "Frontend (Vite) : http://localhost:5173  — API : http://localhost:8080"
else
  echo "Application : http://localhost:8080"
fi
wait
