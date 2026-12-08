import pytest

from coqoriko.bot.robots import RobotsTxt
from coqoriko.shield.netguard import BlockedDestination, NetPolicy, ip_is_public

UA = "coqorikobot"


def test_robots_longest_match_and_allow_tie():
    r = RobotsTxt("User-agent: *\nDisallow: /dossier/\nAllow: /dossier/public\nDisallow: /*.pdf$\nCrawl-delay: 3\n"
                  "Sitemap: https://ex.fr/sitemap.xml")
    assert not r.can_fetch(UA, "https://ex.fr/dossier/x")
    assert r.can_fetch(UA, "https://ex.fr/dossier/public/page")
    assert not r.can_fetch(UA, "https://ex.fr/doc/fichier.pdf")
    assert r.can_fetch(UA, "https://ex.fr/doc/fichier.pdf?v=1")
    assert r.can_fetch(UA, "https://ex.fr/")
    assert r.crawl_delay(UA) == 3
    assert r.sitemaps == ["https://ex.fr/sitemap.xml"]
    tie = RobotsTxt("User-agent: *\nDisallow: /page\nAllow: /page\n")
    assert tie.can_fetch(UA, "https://ex.fr/page")


def test_robots_specific_group_wins():
    r = RobotsTxt("User-agent: *\nDisallow: /\n\nUser-agent: COQORIKOBot\nDisallow: /prive/\n")
    assert r.can_fetch(UA, "https://ex.fr/public")
    assert not r.can_fetch(UA, "https://ex.fr/prive/a")
    other = RobotsTxt("User-agent: autrebot\nDisallow: /\n")
    assert other.can_fetch(UA, "https://ex.fr/x")
    # « bot » ne doit pas correspondre par sous-chaîne
    sub = RobotsTxt("User-agent: bot\nDisallow: /\n")
    assert sub.can_fetch(UA, "https://ex.fr/x")


def test_robots_http_status_semantics():
    assert RobotsTxt("", 404).can_fetch(UA, "https://ex.fr/x")
    assert not RobotsTxt("", 503).can_fetch(UA, "https://ex.fr/x")


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "192.168.1.1", "172.16.5.4", "169.254.169.254", "100.64.0.1",
                                "0.0.0.0", "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "224.0.0.1", "2001:db8::1"])
def test_private_ips_blocked(ip):
    assert not ip_is_public(ip)


def test_public_ip_allowed():
    assert ip_is_public("193.17.12.1")
    assert ip_is_public("2a01:4f8::1")


def test_policy_urls():
    p = NetPolicy()
    for bad in ["file:///etc/passwd", "http://127.0.0.1/", "http://localhost/", "http://user:pw@ex.fr/",
                "http://ex.fr:22/", "http://[::1]/", "http://169.254.169.254/latest/meta-data/", "gopher://ex.fr/",
                "http://metadata.google.internal/", "http://srv.internal/"]:
        with pytest.raises(BlockedDestination):
            p.check_url(bad)
    p.check_url("https://www.exemple.fr/page")
    allow = NetPolicy(allow_private_hosts=("127.0.0.1:8765",))
    allow.check_url("http://127.0.0.1:8765/x")
    with pytest.raises(BlockedDestination):
        allow.check_url("http://127.0.0.1:8766/x")


def test_resolver_filter_rejects_private_answers():
    p = NetPolicy()
    with pytest.raises(BlockedDestination):
        p.filter_addresses("rebind.example", 80, [{"host": "127.0.0.1"}, {"host": "10.0.0.1"}])
    ok = p.filter_addresses("mix.example", 80, [{"host": "10.0.0.1"}, {"host": "193.17.12.1"}])
    assert [a["host"] for a in ok] == ["193.17.12.1"]
