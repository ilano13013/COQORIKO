#!/usr/bin/env bash
# Installation locale de COQORIKO (backend Python + frontend Vue).
# Aucun service tiers : seules les dépendances open source listées dans docs/DEPENDENCIES.md.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-python3}
"$PY" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ requis"'

[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install --upgrade pip >/dev/null
EXTRAS=${COQORIKO_EXTRAS:-postgres,dev}
.venv/bin/pip install -e "backend[$EXTRAS]"

if command -v npm >/dev/null; then
  (cd frontend && npm ci && npm run build)
else
  echo "npm absent : frontend non compilé (Node.js 20+ requis)." >&2
fi

[ -f .env ] || { cp .env.example .env; echo "Fichier .env créé depuis .env.example."; }

.venv/bin/python -m coqoriko migrate
echo
echo "Installation terminée."
echo "  Créer un administrateur : .venv/bin/python -m coqoriko admin-create <identifiant> --role admin"
echo "  Lancer               : scripts/dev.sh"
