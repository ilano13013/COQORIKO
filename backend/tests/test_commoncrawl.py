"""Lecture de l'archive Common Crawl : index trié, blocs, enregistrements WARC (fichiers simulés, sans réseau)."""
import gzip
import json

from coqoriko.bot.urls import normalize_url
from coqoriko.sources.commoncrawl import DATA, CommonCrawl, parse_warc, surt_host

CRAWL = "CC-MAIN-2099-01"


def cdx_line(key, url, status="200", mime="text/html", langs="fra", off=0, length=10, ts="20990101000000"):
    d = {"url": url, "mime-detected": mime, "status": status, "languages": langs, "offset": str(off), "length": str(length),
         "filename": "crawl-data/x.warc.gz"}
    return f"{key} {ts} {json.dumps(d)}"


def build_archive():
    blocks = [
        [cdx_line("fr,aaa)/", "https://aaa.fr/")],
        [cdx_line("fr,exemple)/", "https://www.exemple.fr/"),
         cdx_line("fr,exemple)/a?utm_source=x", "https://www.exemple.fr/a?utm_source=x"),
         cdx_line("fr,exemple)/a", "https://www.exemple.fr/a", ts="20990102000000"),
         cdx_line("fr,exemple)/en", "https://www.exemple.fr/en", langs="eng"),
         cdx_line("fr,exemple)/robots.txt", "https://www.exemple.fr/robots.txt"),
         cdx_line("fr,exemple)/vieux", "https://www.exemple.fr/vieux", status="301")],
        [cdx_line("fr,exemple)/z/b/c", "https://www.exemple.fr/z/b/c"),
         cdx_line("fr,exemple,blog)/", "https://blog.exemple.fr/"),
         cdx_line("fr,zzz)/", "https://zzz.fr/")],
    ]
    cdx, cluster, pos = b"", [], 0
    for i, blk in enumerate(blocks):
        gz = gzip.compress("\n".join(blk).encode())
        cluster.append(f"{blk[0].split(' ', 2)[0]} {blk[0].split(' ', 2)[1]}\tcdx-00000.gz\t{pos}\t{len(gz)}\t{i + 1}")
        cdx += gz
        pos += len(gz)
    # beaucoup de lignes avant, pour que la dichotomie travaille vraiment
    pad = [f"com,a{i:06d})/ 20990101000000\tcdx-00000.gz\t0\t1\t0" for i in range(20000)]
    files = {
        f"{DATA}/cc-index/collections/{CRAWL}/indexes/cluster.idx": ("\n".join(pad + cluster) + "\n").encode(),
        f"{DATA}/cc-index/collections/{CRAWL}/indexes/cdx-00000.gz": cdx,
        f"{DATA}/crawl-data/index.html": b"<a>CC-MAIN-2098-50</a> <a>CC-MAIN-2099-01</a>",
    }

    def fetch(url, start, end):
        data = files[url]
        if start is None:
            return data
        if start >= len(data):
            return b""
        return data[start:(len(data) if end is None else end + 1)]
    return fetch


def test_surt_host():
    assert surt_host("www.service-public.gouv.fr") == "fr,gouv,service-public"
    assert surt_host("https://fr.wikipedia.org/wiki/X") == "org,wikipedia,fr"


def test_records_from_sorted_index():
    cc = CommonCrawl(fetch=build_archive())
    assert cc.latest_crawls(1) == [CRAWL]
    recs = cc.records("www.exemple.fr", 10, CRAWL, normalize=normalize_url)
    urls = [r.url for r in recs]
    # 200 + HTML + français, sans robots.txt, ni redirection, ni sous-domaine, ni doublon (utm) ; les moins profondes d'abord
    assert urls == ["https://www.exemple.fr/", "https://www.exemple.fr/a", "https://www.exemple.fr/z/b/c"]
    assert recs[1].timestamp == "20990102000000"  # la capture la plus récente
    with_sub = [r.url for r in cc.records("exemple.fr", 10, CRAWL, subdomains=True, normalize=normalize_url)]
    assert "https://blog.exemple.fr/" in with_sub
    assert cc.records("absent.fr", 10, CRAWL) == []


def test_parse_warc_chunked_gzip():
    body = gzip.compress("<html><title>Bonjour</title></html>".encode())
    chunked = hex(len(body))[2:].encode() + b"\r\n" + body + b"\r\n0\r\n\r\n"
    rec = (b"WARC/1.0\r\nWARC-Type: response\r\nWARC-Target-URI: https://www.exemple.fr/a\r\n\r\n"
           b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nTransfer-Encoding: chunked\r\n"
           b"Content-Encoding: gzip\r\n\r\n" + chunked + b"\r\n\r\n")
    p = parse_warc(rec, "https://www.exemple.fr/a")
    assert (p.url, p.status) == ("https://www.exemple.fr/a", 200)
    assert p.body == b"<html><title>Bonjour</title></html>"
    assert p.headers["content-type"].startswith("text/html") and "content-encoding" not in p.headers
