#!/usr/bin/env python3
"""Essai local de COQORIKO, gratuit, sur votre ordinateur (Windows, macOS, Linux).

    python essai.py                      (Windows : py essai.py)
    python essai.py --pages-par-site 100 (exploration plus courte)
    python essai.py --sans-exploration   (relancer sans explorer, avec l'index déjà constitué)
    python essai.py --import-cc 500      (importer d'abord 500 pages par site depuis Common Crawl : rapide)
    python essai.py --import-fineweb 5000 (importer 5 000 pages françaises de FineWeb-2, tous sujets)

Prérequis gratuit : Python 3.11 ou plus récent (python.org) — sous Windows, essai.bat l'installe tout seul.
Node.js (nodejs.org) n'est nécessaire que si l'interface n'est pas déjà construite (frontend/dist).
Ce script installe le reste dans le dossier du projet (sous-dossier .venv) : rien n'est installé ailleurs.
Les sites explorés se choisissent dans essai/sites.txt ; les données sont rangées dans data/essai.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / ".coqoriko-installe"
DIST = ROOT / "frontend" / "dist" / "index.html"


def say(msg: str) -> None:
    print(f"[COQORIKO] {msg}", flush=True)


def stop(msg: str) -> None:
    print(f"\n[COQORIKO] Impossible de continuer : {msg}\n", file=sys.stderr)
    sys.exit(1)


def run(cmd: list[str], cwd: Path = ROOT) -> None:
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        stop(f"la commande « {' '.join(map(str, cmd))} » a échoué (code {r.returncode}).")


def install_backend() -> None:
    if sys.version_info < (3, 11):
        stop(f"Python 3.11 ou plus récent est requis (version actuelle : {sys.version.split()[0]}). "
             "Téléchargement gratuit : https://www.python.org/downloads/")
    if not PY.exists():
        say("Création de l'environnement Python (.venv)…")
        run([sys.executable, "-m", "venv", str(VENV)])
    fingerprint = hashlib.sha256((ROOT / "backend" / "pyproject.toml").read_bytes()).hexdigest()
    if not STAMP.exists() or STAMP.read_text(encoding="utf-8") != fingerprint:
        say("Installation des composants Python (une seule fois, quelques minutes)…")
        run([str(PY), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
        run([str(PY), "-m", "pip", "install", "--quiet", "-e", str(ROOT / "backend")])
        STAMP.write_text(fingerprint, encoding="utf-8")


def build_frontend() -> None:
    src = ROOT / "frontend" / "src"
    newest_src = max((p.stat().st_mtime for p in src.rglob("*") if p.is_file()), default=0)
    if DIST.exists() and DIST.stat().st_mtime >= newest_src:
        return
    npm = shutil.which("npm")
    if not npm and DIST.exists():
        return  # interface déjà construite (fournie dans le zip) : Node.js n'est pas nécessaire
    if not npm:
        stop("Node.js est requis pour construire l'interface (une seule fois). "
             "Téléchargement gratuit, version LTS : https://nodejs.org/")
    say("Construction de l'interface (une seule fois, environ une minute)…")
    if not (ROOT / "frontend" / "node_modules").exists():
        run([npm, "ci", "--no-audit", "--no-fund"], cwd=ROOT / "frontend")
    run([npm, "run", "build"], cwd=ROOT / "frontend")


def main() -> None:
    os.chdir(ROOT)
    install_backend()
    build_frontend()
    say("Démarrage. Pour arrêter : Ctrl+C dans cette fenêtre.")
    try:
        sys.exit(subprocess.call([str(PY), "-m", "coqoriko", "essai", *sys.argv[1:]], cwd=ROOT))
    except KeyboardInterrupt:
        say("Arrêté.")


if __name__ == "__main__":
    main()
