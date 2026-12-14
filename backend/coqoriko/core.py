"""Assemblage des composants COQORIKO (injection de dépendances simple)."""
from __future__ import annotations

from dataclasses import dataclass

from .config import Settings, get_settings
from .db import Database
from .espaces import Espaces
from .index.engine import IndexEngine, make_engine
from .index.service import Indexer
from .metrics import SearchMetrics
from .query.language import LanguageResources
from .search import SearchService


@dataclass
class Core:
    settings: Settings
    db: Database
    engine: IndexEngine
    indexer: Indexer
    lang: LanguageResources
    metrics: SearchMetrics
    search: SearchService
    espaces: Espaces | None = None

    def __post_init__(self):
        if self.espaces is None:
            self.espaces = Espaces(self.db)

    @classmethod
    def build(cls, settings: Settings | None = None, db: Database | None = None) -> "Core":
        s = settings or get_settings()
        db = db or Database(s.db_url)
        db.migrate()
        kw = {"url": s.meili_url, "key": s.meili_key} if s.index_engine == "meilisearch" else {}
        engine = make_engine(db, s.index_engine, **kw)
        indexer = Indexer(db, engine)
        lang = LanguageResources(db, engine)
        metrics = SearchMetrics(db)
        return cls(s, db, engine, indexer, lang, metrics, SearchService(db, engine, lang, metrics))

    def make_crawler(self):
        from .bot.crawler import Crawler

        return Crawler(self.db, self.settings, self.indexer)
