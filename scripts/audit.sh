#!/usr/bin/env bash
# Audit des vulnérabilités connues des dépendances (gratuit : bases publiques PyPI/OSV et registre npm).
# À lancer avant chaque mise en ligne et régulièrement ensuite. Code de sortie non nul si une faille est connue.
set -euo pipefail
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
python3 -m venv "$TMP/venv"
"$TMP/venv/bin/pip" install --quiet pip-audit
.venv/bin/pip freeze --exclude-editable > "$TMP/requirements.txt"
echo "== Python ($(wc -l < "$TMP/requirements.txt") paquets)"
"$TMP/venv/bin/pip-audit" --progress-spinner off -r "$TMP/requirements.txt"
echo "== JavaScript (interface)"
(cd frontend && npm audit)
