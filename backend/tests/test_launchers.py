"""Lanceurs Windows : l'invite de commandes lit mal les accents et les fins de ligne mélangées
(lignes découpées au hasard, « 'xxx' n'est pas reconnu en tant que commande interne »)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_bat_files_are_ascii_with_crlf():
    bats = sorted(ROOT.glob("*.bat"))
    assert bats
    for bat in bats:
        raw = bat.read_bytes()
        assert raw.isascii(), f"{bat.name} contient des caractères non ASCII"
        assert raw.count(b"\n") == raw.count(b"\r\n"), f"{bat.name} : fins de ligne non CRLF"
