"""Interface en ligne de commande : ``python -m coqoriko <commande>``."""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import time
import logging
import sys
from pathlib import Path


def _core():
    from .core import Core

    return Core.build()


def cmd_migrate(a):
    from .config import get_settings
    from .db import Database

    db = Database(get_settings().db_url)
    applied = db.migrate()
    print(f"Migrations appliquées : {applied or 'aucune (à jour)'}")


def cmd_seed(a):
    core = _core()
    urls = list(a.urls)
    if a.file:
        urls += [ln.strip() for ln in Path(a.file).read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.startswith("#")]
    n = core.make_crawler().add_seeds(urls, a.priority)
    print(f"{len(urls)} graines reçues, {n} nouvelles URL dans la file.")


def cmd_crawl(a):
    from .bot.crawler import set_crawler_state
    from .rank.authority import compute_authority

    core = _core()
    if a.only_domains:
        core.settings.crawl_only_domains = tuple(d.lower() for d in a.only_domains)
    if a.max_per_domain:
        core.settings.crawl_max_pages_per_domain = a.max_per_domain
    if a.seeds:
        core.make_crawler().add_seeds(a.seeds, 1.0)
    set_crawler_state(core.db, "running")
    crawler = core.make_crawler()
    if a.concurrency:
        crawler.s.crawl_concurrency = a.concurrency
    stats = asyncio.run(crawler.run(max_pages=a.max_pages, until_idle=not a.forever, duration=a.duration))
    print(json.dumps(stats.__dict__, ensure_ascii=False, indent=2))
    if not a.no_rank:
        print("Calcul de l'autorité :", compute_authority(core.db))


def cmd_rank(a):
    from .rank.authority import compute_authority
    from .rank.quality import rescore_all

    core = _core()
    if a.quality:
        print(json.dumps({"qualite": rescore_all(core.db)}, ensure_ascii=False))
    print(json.dumps(compute_authority(core.db), ensure_ascii=False))


def cmd_reindex(a):
    core = _core()
    t0 = time.time()
    n = core.indexer.rebuild_all(progress=lambda k: print(f"  {k} documents", flush=True) if k % 1000 == 0 else None)
    print(json.dumps({"reindexes": n, "duree_s": round(time.time() - t0, 1)}, ensure_ascii=False))


def cmd_serve(a):
    import uvicorn

    from .api.app import create_app

    app = create_app(_core(), with_crawler=a.with_crawler)
    uvicorn.run(app, host=a.host, port=a.port, proxy_headers=False, server_header=False, log_level="info")


def read_sites(path: str) -> list[str]:
    """Une adresse par ligne ; lignes vides et commentaires (#) ignorés ; « exemple.fr » → https://exemple.fr/."""
    from .bot.urls import normalize_url

    out = []
    for raw in open(path, encoding="utf-8"):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "://" not in line:
            line = "https://" + line
        u = normalize_url(line)
        if u and u not in out:
            out.append(u)
    return out


CC_DONE_KEY = "essai.cc_termines"
FW_SOURCE = "fineweb-2"


def _import_cc(core, sites: list[str], pages: int, crawl: str | None, lang: str | None, subdomains: bool,
               reprise: bool = False) -> None:
    """``reprise`` (essai) : les sites déjà importés lors d'un lancement précédent sont sautés."""
    from urllib.parse import urlsplit

    from .rank.authority import compute_authority
    from .sources.cc_import import import_site

    from .settings_store import get_setting, set_setting

    hosts = list(dict.fromkeys((urlsplit(u if "://" in u else "https://" + u).hostname or "").lower() for u in sites))
    done_map: dict = get_setting(core.db, CC_DONE_KEY, {}) if reprise else {}
    if reprise:
        # sites importés par une version sans mémoire de reprise : reconnus à leurs pages déjà traitées
        for h in hosts:
            if done_map.get(h, 0) < pages:
                n = core.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE source = ? AND status = 'done'", (h,), default=0)
                if n >= 0.9 * pages:
                    done_map[h] = pages
        skipped = [h for h in hosts if done_map.get(h, 0) >= pages]
        hosts = [h for h in hosts if done_map.get(h, 0) < pages]
        if skipped:
            print(f"Common Crawl : {len(skipped)} site(s) déjà importés lors d'un lancement précédent, "
                  f"{len(hosts)} restant(s).", flush=True)
        if not hosts:
            return
    print(f"Import depuis Common Crawl (archive publique du web) : {len(hosts)} site(s), jusqu'à {pages} pages chacun.")
    lock = __import__("threading").Lock()
    async def all_sites() -> int:
        sem = asyncio.Semaphore(3)  # trois sites à la fois (chaque site reste traité poliment)

        async def one(h: str) -> int:
            async with sem:
                try:
                    n = (await import_site(core, h, pages, crawl, lang, subdomains,
                                           say=lambda m: print(m, flush=True)))["indexees"]
                    if reprise:  # site terminé : il ne sera pas repris au prochain lancement
                        with lock:
                            done_map[h] = pages
                            set_setting(core.db, CC_DONE_KEY, done_map)
                    return n
                except Exception as e:  # un site en échec n'arrête pas les autres (il sera repris)
                    print(f"{h} : import impossible ({e}).", flush=True)
                    return 0
        return sum(await asyncio.gather(*(one(h) for h in hosts if h)))

    total = asyncio.run(all_sites())
    if total:
        print("Calcul de l'autorité :", compute_authority(core.db))
        core.lang.refresh(force=True)
    print(f"Import terminé : {total} pages ajoutées à l'index.")


def _import_fineweb(core, pages: int, since: int) -> None:
    from .rank.authority import compute_authority
    from .sources.cc_import import import_fineweb

    print("Import depuis FineWeb-2 (pages web françaises, licence ODC-By 1.0, à partir de Common Crawl).")
    try:
        n = asyncio.run(import_fineweb(core, pages, since))["indexees"]
    except Exception as e:
        print(f"Import FineWeb-2 impossible ({e}).")
        n = 0
    if n:
        print("Calcul de l'autorité :", compute_authority(core.db))
        core.lang.refresh(force=True)
    print(f"Import terminé : {n} pages ajoutées à l'index.")


def _import_populaires(core, n: int) -> None:
    """Pages d'accueil des sites les plus cités du web : moitié tous pays, moitié en .fr."""
    from .rank.authority import compute_authority
    from .sources.cc_import import import_homepages
    from .sources.commoncrawl import CommonCrawl
    from .sources.populaires import top_hosts

    s = core.settings
    say = lambda m: print(m, flush=True)  # noqa: E731
    try:
        cc = CommonCrawl(f"{s.bot_name}/{s.bot_version} (sites populaires ; +{s.bot_info_url or s.public_base_url})")
        hosts = top_hosts(cc, n // 2, say=say)
        bases = {h.removeprefix("www.") for h in hosts}
        hosts += [h for h in top_hosts(cc, n, tld="fr", say=lambda m: None) if h.removeprefix("www.") not in bases][:n - len(hosts)]
        out = asyncio.run(import_homepages(core, hosts, say=say))
    except Exception as e:
        print(f"Sites populaires : import impossible ({e}).", flush=True)
        return
    if out["indexees"]:
        compute_authority(core.db)
        core.lang.refresh(force=True)


def _essai_imports(core, sites: list[str], import_cc: int, import_fw: int, populaires: int = 0) -> None:
    """Imports de l'essai, avec reprise : fermer la fenêtre puis relancer complète l'import là où il s'était
    arrêté (sites Common Crawl déjà faits sautés ; FineWeb-2 : objectif total, pas un nouvel ajout)."""
    import threading

    # Common Crawl et FineWeb-2 en parallèle : FineWeb (pages déjà extraites, rapides) n'attend plus la fin
    # des 200 sites ; les deux partagent la base sans se gêner (l'indexation ne prend que ~20 ms par page).
    t_cc = None
    if sites and import_cc:
        t_cc = threading.Thread(target=_import_cc, args=(core, sites, import_cc, None, "fra", False),
                                kwargs={"reprise": True}, name="import-cc", daemon=True)
        t_cc.start()
    t_pop = None
    if populaires:  # pages d'accueil : quelques minutes, et les recherches par nom de site fonctionnent
        t_pop = threading.Thread(target=_import_populaires, args=(core, populaires), name="import-populaires", daemon=True)
        t_pop.start()
    _essai_fineweb(core, import_fw)
    for t in (t_cc, t_pop):
        if t:
            t.join()


def _essai_fineweb(core, import_fw: int) -> None:
    if import_fw:
        deja = int(core.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE source = ? AND status = 'done'",
                                  (FW_SOURCE,), default=0))
        reste = max(0, import_fw - deja)
        if deja:
            print(f"FineWeb-2 : {deja} pages déjà importées lors d'un lancement précédent, {reste} restante(s).",
                  flush=True)
        if reste:
            _import_fineweb(core, reste, 2022)


def cmd_importer(a):
    sites = list(a.site or []) + (read_sites(a.fichier) if a.fichier else [])
    if not sites and not a.fineweb and not a.populaires:
        raise SystemExit("Indiquez un site (--site www.exemple.fr), un fichier (--fichier essai/sites.txt) "
                         "ou un nombre de pages FineWeb-2 (--fineweb 5000).")
    core = _core()
    if sites:
        _import_cc(core, sites, a.pages, a.archive, None if a.langue == "toutes" else a.langue, a.sous_domaines)
    if a.fineweb:
        _import_fineweb(core, a.fineweb, a.depuis)
    if a.populaires:
        _import_populaires(core, a.populaires)


def cmd_essai(a):
    """Essai local : explore les sites choisis, ouvre le moteur et active la notation des résultats."""
    import os
    import threading
    import webbrowser
    from urllib.parse import urlsplit

    from .config import REPO_DIR, get_settings

    os.environ.setdefault("COQORIKO_DATA_DIR", str(REPO_DIR / "data" / "essai"))
    os.environ["COQORIKO_FEEDBACK"] = "1"
    get_settings.cache_clear()
    sites = [] if a.sans_exploration else read_sites(a.sites)
    if not a.sans_exploration and not sites:
        raise SystemExit(f"Aucun site dans {a.sites} : ajoutez une adresse par ligne.")
    s = get_settings()
    s.crawl_only_domains = tuple(dict.fromkeys(urlsplit(u).hostname for u in sites))
    s.crawl_max_pages_per_domain = a.pages_par_site
    core = _core()
    from .settings_store import get_setting

    if s.crawl_only_domains:  # sites des pages signalées manquantes lors des essais précédents
        extra = get_setting(core.db, "essai.domaines_signales", []) or []
        s.crawl_only_domains = tuple(dict.fromkeys([*s.crawl_only_domains, *extra]))
    from .bot.crawler import set_crawler_state

    import_cc, import_fw = a.import_cc, a.import_fineweb
    if a.grand_index:  # objectif d'environ 100 000 pages : grands sites français + pages variées
        import_cc, import_fw = import_cc or 600, import_fw or 60000
    populaires = a.populaires or (10000 if a.grand_index else 0)
    importing = bool((sites and import_cc) or import_fw or populaires)
    if importing:
        def run_imports():
            _essai_imports(core, sites, import_cc, import_fw, populaires)
            print(f"\n[COQORIKO] Imports terminés : {core.db.scalar('SELECT COUNT(*) AS n FROM documents', default=0)} "
                  "pages dans l'index.\n", flush=True)
        # le moteur s'ouvre tout de suite ; les pages importées apparaissent au fil de l'eau
        threading.Thread(target=run_imports, name="imports", daemon=True).start()
    if sites:
        core.make_crawler().add_seeds(sites, 1.0)
        set_crawler_state(core.db, "running")
    n = core.db.scalar("SELECT COUNT(*) AS n FROM documents", default=0)
    url = f"http://127.0.0.1:{a.port}/"
    if sites:
        crawl = (f"exploration en arrière-plan : {len(sites)} sites, {a.pages_par_site} pages max. par site, "
                 "1 page par seconde et par site ; premiers résultats après une minute environ")
    else:
        crawl = "exploration désactivée (--sans-exploration)"
    if importing:
        parts = ([f"{import_cc} pages par site depuis Common Crawl"] if sites and import_cc else []) \
            + ([f"{import_fw} pages de FineWeb-2"] if import_fw else []) \
            + ([f"accueil des {populaires} sites les plus connus"] if populaires else [])
        crawl += ("\n                  + import en arrière-plan : " + " ; ".join(parts)
                  + " (progression affichée ici ; vous pouvez chercher pendant ce temps)")
    print(f"""
COQORIKO — mode essai
  Données       : {s.data_dir}
  Pages indexées : {n} ({crawl})
  Moteur        : {url}
  Vos avis      : boutons Bon / Moyen / KO sous chaque résultat ; export : {url}api/feedback/export
                  ou « coqoriko avis --dossier <dossier> »
  Arrêter       : Ctrl+C (l'exploration reprendra où elle s'est arrêtée)
""")
    if not a.sans_navigateur:
        threading.Timer(2.0, lambda: webbrowser.open(url)).start()
    import uvicorn

    from .api.app import create_app

    app = create_app(core, with_crawler=bool(sites))
    uvicorn.run(app, host="127.0.0.1", port=a.port, proxy_headers=False, server_header=False, log_level="warning")


def cmd_avis(a):
    """Exporte les avis du mode essai : rapport lisible (.md) et jeu de jugements (.json) pour « bench »."""
    import os
    from datetime import datetime

    from .config import REPO_DIR, get_settings
    from .feedback import export_markdown, export_qrels

    os.environ.setdefault("COQORIKO_DATA_DIR", str(REPO_DIR / "data" / "essai"))
    get_settings.cache_clear()
    core = _core()
    os.makedirs(a.dossier, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    md = os.path.join(a.dossier, f"coqoriko-avis-{stamp}.md")
    js = os.path.join(a.dossier, f"coqoriko-avis-{stamp}.json")
    with open(md, "w", encoding="utf-8") as f:
        f.write(export_markdown(core.db))
    with open(js, "w", encoding="utf-8") as f:
        json.dump(export_qrels(core.db), f, ensure_ascii=False, indent=1)
    print(f"Rapport : {md}\nJugements : {js}  (mesure : coqoriko bench --qrels {js})")


def cmd_search(a):
    core = _core()
    res = core.search.search(a.query, per_page=a.n, explain=a.explain, record=False)
    if res.corrected_query:
        print(f"(résultats pour : {res.corrected_query})")
    print(f"{res.total} résultats en {res.took_ms} ms — intention : {res.intent.get('principale')}")
    for i, r in enumerate(res.results, 1):
        print(f"{i:2}. {r['title']}\n    {r['url']}\n    {r['snippet'][:160]}")
        if a.explain:
            print(f"    score={r['score']} {r['features']}")


def cmd_admin_create(a):
    from .shield.auth import create_admin

    core = _core()
    pw = a.password or getpass.getpass("Mot de passe (12 caractères minimum) : ")
    info = create_admin(core.db, a.username, pw, a.role)
    print(f"Utilisateur « {info['username']} » créé (rôle {info['role']}).")
    if info["totp_secret"]:
        print("Double authentification — enregistrez ce secret dans votre application TOTP (affiché une seule fois) :")
        print(f"  secret : {info['totp_secret']}")
        print(f"  URI    : {info['totp_uri']}")


def cmd_bench(a):
    from .bench import evaluate, load_qrels

    core = _core()
    qrels = load_qrels(a.qrels)
    if not qrels:
        print("Aucun fichier de jugements trouvé.", file=sys.stderr)
        sys.exit(1)
    res = evaluate(core.search, qrels)
    if not a.verbose:
        res.pop("detail")
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_stats(a):
    core = _core()
    q = core.db.scalar
    print(json.dumps({
        "documents": q("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL", default=0),
        "domaines": q("SELECT COUNT(DISTINCT domain) AS n FROM documents", default=0),
        "termes": q("SELECT COUNT(*) AS n FROM terms WHERE df > 0", default=0),
        "frontiere": {r["status"]: r["n"] for r in core.db.query("SELECT status, COUNT(*) AS n FROM frontier GROUP BY status")},
        "base_mo": round(core.db.size_bytes() / 1e6, 2),
    }, ensure_ascii=False, indent=2))


def cmd_remove(a):
    from .bot.urls import normalize_url

    core = _core()
    # D'abord l'URL telle quelle : un document enregistré avant un changement des règles de normalisation
    # (« ?limit=60 ») ne correspond plus à sa forme normalisée, qui désigne une AUTRE page.
    exact = core.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE url = ?", (a.url,), 0)
    url = a.url if exact else normalize_url(a.url)
    ok = core.indexer.remove_url(url) if url else False
    if a.block and url:
        import time

        core.db.execute("INSERT INTO url_blocklist(url, reason, created_at) VALUES (?, ?, ?) ON CONFLICT(url) DO NOTHING",
                        (url, "cli", time.time()))
    print("supprimé" if ok else "absent de l'index")


def _espace_code(core, esp) -> str:
    base = core.settings.public_base_url.rstrip("/")
    return (f"  Widget à coller dans une page du site :\n"
            f"    <div id=\"coqoriko\"></div>\n"
            f"    <script src=\"{base}/widget.js\" data-cle=\"{esp.cle}\" defer></script>\n"
            f"  Page de résultats hébergée : {base}/site/{esp.cle}?q=...")


def _espace_print(core, esp, code: bool = False) -> None:
    sv = core.espaces
    print(f"#{esp.id} {esp.nom} {'(actif)' if esp.actif else '(DÉSACTIVÉ)'}")
    print(f"  clé       : {esp.cle}")
    print(f"  domaines  : {', '.join(esp.domaines)} (sous-domaines compris)")
    print(f"  origines  : {', '.join(esp.origines) or '—'}")
    print(f"  couleur   : {esp.couleur}")
    quota = f" / {esp.quota_mensuel}" if esp.quota_mensuel else " (sans quota)"
    print(f"  pages indexées : {sv.documents(esp)} · recherches ce mois : {sv.used(esp)}{quota}")
    if code:
        print(_espace_code(core, esp))


def _espace_demo(core, a) -> None:
    """Essai local : crée (ou reprend) un espace sur un site déjà indexé et ouvre sa page de résultats."""
    import urllib.request
    import webbrowser

    from .espaces import domain_sql, normalize_host

    sv = core.espaces
    if a.domaine:
        host = normalize_host(a.domaine[0])
    else:
        row = core.db.query_one("SELECT domain, COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL "
                                "GROUP BY domain ORDER BY n DESC LIMIT 1")
        if not row:
            sys.exit("L'index est vide : lancez d'abord essai.bat et laissez-le explorer quelques minutes.")
        host = normalize_host(row["domain"])
    esp = next((e for e in sv.list() if e.domaines == (host,)), None)
    if esp is None:
        esp = sv.create(a.nom or f"Démo — {host}", [host], None, a.couleur or "#002395")
        print(f"Espace de démonstration créé pour {host}.")
    from .settings_store import set_setting

    set_setting(core.db, "offre.demo_cle", esp.cle)  # démonstration aussi sur la page commerciale
    cond, params = domain_sql(esp.domaines)
    n = core.db.scalar(f"SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL AND {cond}", params, default=0)
    base = core.settings.public_base_url.rstrip("/")
    url = f"{base}/site/{esp.cle}"
    print(f"Espace « {esp.nom} » : recherche limitée à {host} ({n} pages indexées).")
    print(f"Page de résultats hébergée : {url}")
    print(f"Page commerciale (avec cette démonstration) : {base}/pour-votre-site")
    print("Code du widget pour un vrai site :")
    print(_espace_code(core, esp).split("\n", 1)[1].rsplit("\n", 1)[0])
    try:
        urllib.request.urlopen(f"{base}/api/health", timeout=3)
    except Exception:
        print("\nLe moteur ne répond pas : lancez essai.bat dans une autre fenêtre, laissez-la ouverte,")
        print(f"puis ouvrez {url} dans votre navigateur.")
        return
    if not a.sans_navigateur:
        webbrowser.open(url)


def cmd_espace(a):
    import os

    from .config import REPO_DIR
    from .espaces import EspaceInvalide, seed_urls

    if a.essai:  # même base que « coqoriko essai »
        os.environ.setdefault("COQORIKO_DATA_DIR", str(REPO_DIR / "data" / "essai"))
    core = _core()
    sv = core.espaces
    try:
        if a.action == "demo":
            _espace_demo(core, a)
            return
        if a.action == "creer":
            if not a.nom or not a.domaine:
                sys.exit("Indiquez --nom et au moins un --domaine.")
            esp = sv.create(a.nom, a.domaine, a.origine or None, a.couleur or "#002395", a.quota)
            print("Espace créé.")
            _espace_print(core, esp, code=True)
            print("Ensuite : coqoriko espace explorer", esp.id, "--import-cc 1000   (remplir l'index avec ses pages)")
            return
        if a.action == "liste":
            items = sv.list()
            if not items:
                print("Aucun espace. Créez-en un : coqoriko espace creer --nom \"Mairie de …\" --domaine mairie.fr")
            for esp in items:
                _espace_print(core, esp)
            return
        esp = sv.get(a.espace)
        if not esp:
            sys.exit(f"Espace introuvable : {a.espace}")
        if a.action == "voir":
            _espace_print(core, esp, code=True)
            for u in sv.usage(esp, 12):
                print(f"  {u['mois']} : {u['recherches']} recherches")
        elif a.action == "modifier":
            esp = sv.update(esp.id, nom=a.nom, domaines=a.domaine, origines=a.origine, couleur=a.couleur,
                            quota_mensuel=a.quota, actif=(False if a.desactiver else True if a.activer else None),
                            nouvelle_cle=a.nouvelle_cle)
            print("Espace modifié.")
            _espace_print(core, esp, code=a.nouvelle_cle)
        elif a.action == "supprimer":
            sv.delete(esp.id)
            print(f"Espace #{esp.id} supprimé (les pages indexées restent dans l'index général).")
        elif a.action == "explorer":
            n = core.make_crawler().add_seeds(seed_urls(esp), 1.0)
            print(f"{n} page(s) d'accueil mises en tête de la file du robot (exploration continue par coqoriko crawl).")
            if a.import_cc:
                _import_cc(core, list(esp.domaines), a.import_cc, None, None if a.langue == "toutes" else a.langue, True)
            print(f"Pages indexées pour cet espace : {sv.documents(esp)}")
    except EspaceInvalide as e:
        sys.exit(f"Erreur : {e}")


def cmd_backup(a):
    from datetime import datetime, timezone

    core = _core()
    dest = Path(a.dest or core.settings.data_dir / "backups" /
                f"coqoriko-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.db")
    core.db.backup(dest)
    print(f"Sauvegarde : {dest}")


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser(prog="coqoriko", description="COQORIKO — moteur de recherche souverain")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="appliquer les migrations").set_defaults(f=cmd_migrate)
    sp = sub.add_parser("seed", help="ajouter des URL de départ")
    sp.add_argument("urls", nargs="*")
    sp.add_argument("--file")
    sp.add_argument("--priority", type=float, default=1.0)
    sp.set_defaults(f=cmd_seed)
    sp = sub.add_parser("crawl", help="lancer COQORIKO Bot")
    sp.add_argument("--seeds", nargs="*")
    sp.add_argument("--max-pages", type=int)
    sp.add_argument("--duration", type=float, help="durée maximale en secondes")
    sp.add_argument("--concurrency", type=int)
    sp.add_argument("--forever", action="store_true", help="ne pas s'arrêter lorsque la file est vide")
    sp.add_argument("--no-rank", action="store_true")
    sp.add_argument("--only-domains", nargs="*", help="exploration ciblée : hôtes autorisés uniquement")
    sp.add_argument("--max-per-domain", type=int, help="plafond de pages par hôte")
    sp.set_defaults(f=cmd_crawl)
    sp = sub.add_parser("rank", help="recalculer l'autorité (graphe des liens)")
    sp.add_argument("--quality", action="store_true", help="recalculer aussi qualité et spam de chaque document")
    sp.set_defaults(f=cmd_rank)
    sub.add_parser("reindex", help="reconstruire l'index inversé depuis les documents stockés").set_defaults(f=cmd_reindex)
    sp = sub.add_parser("serve", help="lancer l'API et l'interface")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8080)
    sp.add_argument("--with-crawler", action="store_true", help="exécuter le robot dans le même processus")
    sp.set_defaults(f=cmd_serve)
    sp = sub.add_parser("essai", help="essai local : explorer des sites, ouvrir le moteur, noter les résultats")
    sp.add_argument("--sites", default=str(Path(__file__).resolve().parents[2] / "essai" / "sites.txt"),
                    help="fichier listant les sites à explorer (un par ligne)")
    sp.add_argument("--pages-par-site", type=int, default=300)
    sp.add_argument("--port", type=int, default=8080)
    sp.add_argument("--sans-exploration", action="store_true", help="ne pas explorer, utiliser l'index existant")
    sp.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    sp.add_argument("--import-cc", type=int, default=0, metavar="N",
                    help="importer d'abord jusqu'à N pages par site depuis Common Crawl (rapide ; environ 130 Ko par page)")
    sp.add_argument("--grand-index", action="store_true",
                    help="objectif d'environ 100 000 pages : 600 pages par site (Common Crawl) + 60 000 pages FineWeb-2 ; "
                         "à utiliser avec --sites essai/sites-etendu.txt ; 6 à 8 Go, plusieurs heures")
    sp.add_argument("--populaires", type=int, default=0, metavar="N",
                    help="explorer la page d'accueil des N sites les plus cités du web (--grand-index : 10000)")
    sp.add_argument("--import-fineweb", type=int, default=0, metavar="N",
                    help="importer d'abord N pages françaises tirées au hasard dans FineWeb-2 (environ 60 Ko par page)")
    sp.set_defaults(f=cmd_essai)
    sp = sub.add_parser("importer", help="importer des pages archivées par Common Crawl (archive publique du web)")
    sp.add_argument("--site", action="append", help="site à importer (répétable), ex. www.service-public.gouv.fr")
    sp.add_argument("--fichier", help="fichier de sites (un par ligne), ex. essai/sites.txt")
    sp.add_argument("--pages", type=int, default=1000, help="pages au plus par site (défaut 1000)")
    sp.add_argument("--langue", default="fra", help="code ISO 639-3 (fra) ou « toutes »")
    sp.add_argument("--sous-domaines", action="store_true", help="inclure les sous-domaines du site")
    sp.add_argument("--archive", help="collection Common Crawl (défaut : la plus récente), ex. CC-MAIN-2026-47")
    sp.add_argument("--fineweb", type=int, default=0, metavar="N", help="importer N pages françaises de FineWeb-2 (tirage au hasard)")
    sp.add_argument("--depuis", type=int, default=2022, help="FineWeb-2 : année de collecte minimale (défaut 2022)")
    sp.add_argument("--populaires", type=int, default=0, metavar="N",
                    help="explorer la page d'accueil des N sites les plus cités du web (moitié en .fr)")
    sp.set_defaults(f=cmd_importer)
    sp = sub.add_parser("avis", help="exporter les avis du mode essai")
    sp.add_argument("--dossier", default=".", help="dossier où écrire le rapport et le jeu de jugements")
    sp.set_defaults(f=cmd_avis)
    sp = sub.add_parser("search", help="rechercher depuis le terminal")
    sp.add_argument("query")
    sp.add_argument("-n", type=int, default=10)
    sp.add_argument("--explain", action="store_true")
    sp.set_defaults(f=cmd_search)
    sp = sub.add_parser("admin-create", help="créer un compte d'administration (avec TOTP)")
    sp.add_argument("username")
    sp.add_argument("--password")
    sp.add_argument("--role", default="admin", choices=["admin", "operator", "viewer"])
    sp.set_defaults(f=cmd_admin_create)
    sp = sub.add_parser("bench", help="évaluer la pertinence")
    sp.add_argument("--qrels")
    sp.add_argument("-v", "--verbose", action="store_true")
    sp.set_defaults(f=cmd_bench)
    sub.add_parser("stats", help="statistiques de l'index").set_defaults(f=cmd_stats)
    sp = sub.add_parser("remove", help="retirer une URL de l'index")
    sp.add_argument("url")
    sp.add_argument("--block", action="store_true", help="empêcher sa réindexation")
    sp.set_defaults(f=cmd_remove)
    sp = sub.add_parser("espace", help="moteur pour votre site : espaces clients (recherche limitée à leurs domaines)")
    sp.add_argument("action", choices=["creer", "liste", "voir", "modifier", "supprimer", "explorer", "demo"])
    sp.add_argument("espace", nargs="?", help="numéro ou clé de l'espace (sauf creer et liste)")
    sp.add_argument("--nom")
    sp.add_argument("--domaine", action="append", help="domaine du client (répétable), ex. mairie-exemple.fr")
    sp.add_argument("--origine", action="append",
                    help="site autorisé à afficher le widget (répétable) ; défaut : https://domaine et https://www.domaine")
    sp.add_argument("--couleur", help="couleur principale #RRVVBB")
    sp.add_argument("--quota", type=int, help="recherches par mois (0 = sans quota)")
    sp.add_argument("--activer", action="store_true")
    sp.add_argument("--desactiver", action="store_true")
    sp.add_argument("--nouvelle-cle", action="store_true", help="remplacer la clé (l'ancienne cesse de fonctionner)")
    sp.add_argument("--import-cc", type=int, default=0, metavar="N",
                    help="explorer : importer aussi jusqu'à N pages par domaine depuis Common Crawl")
    sp.add_argument("--langue", default="toutes", help="explorer --import-cc : fra ou toutes (défaut)")
    sp.add_argument("--essai", action="store_true", help="utiliser la base de l'essai local (data/essai)")
    sp.add_argument("--sans-navigateur", action="store_true", help="demo : ne pas ouvrir le navigateur")
    sp.set_defaults(f=cmd_espace)
    sp = sub.add_parser("backup", help="sauvegarde de la base (SQLite)")
    sp.add_argument("--dest")
    sp.set_defaults(f=cmd_backup)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
