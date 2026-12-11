"""Mode essai : notation des résultats, pages manquantes, export (local seulement)."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coqoriko.api.app import create_app
from coqoriko.bench import evaluate
from coqoriko.feedback import export_qrels


def test_feedback_disabled_by_default(crawled):
    crawled.settings.feedback_enabled = False
    with TestClient(create_app(crawled)) as c:
        assert c.get("/api/config").json() == {"essai": False}
        assert c.post("/api/feedback", json={"q": "x", "url": "https://a.fr/", "grade": 2}).status_code == 404
        assert c.get("/api/feedback/export").status_code == 404


def test_feedback_flow_and_export(crawled):
    crawled.settings.feedback_enabled = True
    try:
        with TestClient(create_app(crawled), client=("127.0.0.1", 50000)) as c:
            assert c.get("/api/config").json() == {"essai": True}
            res = c.get("/api/search", params={"q": "histoire tour eiffel"}).json()["results"]
            good, bad = res[0]["url"], res[1]["url"]
            assert c.post("/api/feedback", json={"q": "histoire  tour eiffel", "url": good, "rank": 1, "grade": 2}).status_code == 201
            assert c.post("/api/feedback", json={"q": "histoire tour eiffel", "url": bad, "rank": 2, "grade": 1}).status_code == 201
            # changer d'avis remplace l'avis précédent
            assert c.post("/api/feedback", json={"q": "histoire tour eiffel", "url": bad, "rank": 2, "grade": 0,
                                                 "comment": "hors sujet"}).status_code == 201
            assert c.post("/api/feedback", json={"q": "histoire tour eiffel", "url": "https://exemple.fr/attendue?utm_source=x",
                                                 "kind": "missing"}).status_code == 201
            assert c.post("/api/feedback", json={"q": "x", "url": good}).status_code == 422  # note manquante
            assert c.post("/api/feedback", json={"q": "x", "url": "javascript:alert(1)", "grade": 2}).status_code == 422
            avis = c.get("/api/feedback", params={"q": "histoire tour eiffel"}).json()["avis"]
            assert len(avis) == 3

            md = c.get("/api/feedback/export", params={"format": "md"})
            assert md.status_code == 200 and "attachment" in md.headers["content-disposition"]
            assert "KO (rang 2)" in md.text and "hors sujet" in md.text and "MANQUANTE" in md.text
            data = c.get("/api/feedback/export", params={"format": "json"}).json()
            item = data["queries"][0]
            assert item["q"] == "histoire tour eiffel"
            assert item["relevant"] == {good: 2, "https://exemple.fr/attendue": 3}
            assert item["ko"][0]["url"] == bad

        # export refusé à un ordinateur distant, même si le mode essai est activé par erreur
        with TestClient(create_app(crawled), client=("203.0.113.7", 50000)) as remote:
            assert remote.get("/api/feedback/export").status_code == 403

        # le jeu exporté est directement mesurable
        r = evaluate(crawled.search, export_qrels(crawled.db))
        assert r["requetes"] == 1 and 0 < r["ndcg@10"] <= 1
        json.dumps(export_qrels(crawled.db))
    finally:
        crawled.settings.feedback_enabled = False
