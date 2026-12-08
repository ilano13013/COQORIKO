"""DONNÉES DE TEST — deux sites web FICTIFS servis localement pour valider la chaîne complète
(exploration → extraction → déduplication → indexation → recherche → classement).

Ces contenus sont rédigés pour les tests, isolés de la production et ne doivent jamais être
présentés comme des résultats réels.

Comportements simulés : robots.txt (zone interdite), sitemap.xml (page orpheline), redirection 301,
URL canonique, noindex, doublon exact, page de spam, piège calendrier, page supprimée (404 à la
demande), données structurées (NewsArticle, Recipe, VideoObject), images et vidéos.
"""
from __future__ import annotations

import json

from aiohttp import web

FOOT = "<footer class='footer'>Site fictif de test COQORIKO — <a href='/'>Accueil</a></footer>"


def page(title: str, body: str, desc: str = "", head: str = "", lang: str = "fr") -> str:
    return (f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'><title>{title}</title>"
            f"<meta name='description' content='{desc}'>{head}</head><body>"
            f"<nav class='menu'><a href='/'>Accueil</a> <a href='/sitemap-humain.html'>Plan</a></nav>"
            f"<main>{body}</main>{FOOT}</body></html>")


def ld(obj: dict) -> str:
    return f"<script type='application/ld+json'>{json.dumps(obj, ensure_ascii=False)}</script>"


HYBRIDE = """<h1>Voiture hybride ou électrique : quelle différence ?</h1>
<p>La différence entre une voiture hybride et une voiture électrique tient d'abord à la motorisation. Une voiture
hybride associe un moteur thermique à essence et un ou plusieurs moteurs électriques alimentés par une petite batterie.
Une voiture électrique fonctionne uniquement grâce à son moteur électrique et à une grande batterie rechargeable.</p>
<h2>Autonomie et recharge</h2>
<p>L'hybride se recharge en roulant, grâce au freinage régénératif, et n'a pas besoin de borne. L'hybride
rechargeable dispose d'une prise et parcourt environ cinquante kilomètres en mode électrique. La voiture électrique
offre aujourd'hui entre deux cents et six cents kilomètres d'autonomie et se recharge sur une prise domestique,
une wallbox ou une borne rapide.</p>
<h2>Coût d'usage</h2>
<p>Le coût au kilomètre d'une voiture électrique est généralement inférieur, car l'électricité coûte moins cher que
le carburant et l'entretien est réduit. Le prix d'achat reste en revanche plus élevé, même si les aides à l'achat
réduisent l'écart. Pour de longs trajets fréquents sans borne, l'hybride reste un compromis pratique.</p>"""

WIFI = """<h1>Comment réparer le Wi-Fi sous Windows 11</h1>
<p>Si le wifi ne fonctionne plus sous Windows 11, commencez par vérifier que le mode avion est désactivé et que la
carte réseau sans fil est activée dans les paramètres. Redémarrez ensuite votre box et votre ordinateur.</p>
<h2>Utiliser l'utilitaire de résolution des problèmes</h2>
<p>Ouvrez Paramètres, Système, Résolution des problèmes, puis lancez l'outil dédié aux connexions Internet. Il
réinitialise souvent la pile réseau et corrige les erreurs de configuration les plus courantes.</p>
<h2>Mettre à jour le pilote de la carte Wi-Fi</h2>
<p>Dans le Gestionnaire de périphériques, faites un clic droit sur la carte réseau sans fil et choisissez Mettre à
jour le pilote. Si le problème est apparu après une mise à jour de Windows 11, revenez à la version précédente du
pilote. En dernier recours, la commande netsh winsock reset réinitialise la configuration réseau.</p>"""

PC_GAMING = """<h1>Choisir un PC gaming à moins de 800 euros</h1>
<p>Avec un budget de 800 euros, il est possible d'assembler un PC gaming équilibré capable de faire tourner les jeux
récents en 1080p. La priorité doit aller à la carte graphique, qui représente près de la moitié du budget.</p>
<h2>Configuration conseillée</h2>
<p>Un processeur à six cœurs, 16 Go de mémoire vive, un SSD NVMe de 1 To et une alimentation certifiée de 650 watts
forment une base solide. Comparez les prix entre plusieurs vendeurs et surveillez les promotions avant d'acheter.</p>
<p>Le meilleur PC gaming pas cher est celui qui correspond à vos jeux : un écran 144 Hz, un clavier et une souris
de qualité améliorent aussi l'expérience.</p>"""

RESTOS = """<h1>Les meilleurs restaurants de Marseille</h1>
<p>Marseille compte de nombreux restaurants autour du Vieux-Port, du Panier et de la Corniche. La bouillabaisse,
spécialité marseillaise à base de poissons de roche, se déguste dans plusieurs adresses historiques du port.</p>
<p>Pour une cuisine méditerranéenne simple, les restaurants du quartier de Noailles proposent des plats venus de
toute la Méditerranée. Pensez à réserver le week-end, surtout en été.</p>"""

EIFFEL = """<h1>L'histoire de la tour Eiffel</h1>
<p>La tour Eiffel a été construite par l'entreprise de Gustave Eiffel pour l'Exposition universelle de 1889 à Paris.
Haute de 330 mètres aujourd'hui, elle fut pendant plus de quarante ans le plus haut monument du monde.</p>
<p>Critiquée par de nombreux artistes lors de sa construction, la tour devait être démontée après vingt ans. Son
utilité pour les expériences de radiotélégraphie lui a permis d'être conservée. Elle est devenue le symbole de Paris
et l'un des monuments les plus visités au monde.</p>"""

RATATOUILLE = """<h1>Recette de la ratatouille provençale</h1>
<img src='/img/ratatouille.jpg' alt='Ratatouille provençale dans une cocotte' width='800' height='533'>
<p>La ratatouille est un plat provençal à base de légumes d'été mijotés : aubergines, courgettes, poivrons,
tomates et oignons, avec de l'huile d'olive, de l'ail et des herbes de Provence.</p>
<p>Faites revenir chaque légume séparément pour qu'il garde sa texture, puis laissez mijoter l'ensemble à feu doux
pendant quarante minutes. La ratatouille se déguste chaude ou froide, et elle est encore meilleure le lendemain.</p>"""

PHOTOSYNTHESE = """<h1>La photosynthèse expliquée simplement</h1>
<p>La photosynthèse est le processus par lequel les plantes, les algues et certaines bactéries utilisent l'énergie
de la lumière pour transformer le dioxyde de carbone et l'eau en glucose et en oxygène.</p>
<p>Elle se déroule dans les chloroplastes, grâce à la chlorophylle, un pigment vert qui absorbe la lumière. La phase
lumineuse produit de l'énergie chimique ; le cycle de Calvin fixe ensuite le carbone pour fabriquer des sucres.</p>"""

RGPD = """<h1>Le RGPD expliqué : vos droits sur vos données personnelles</h1>
<p>Le règlement général sur la protection des données, ou RGPD, s'applique depuis mai 2018 dans l'Union européenne.
Il encadre la collecte et le traitement des données personnelles par les entreprises et les administrations.</p>
<p>Chaque personne dispose d'un droit d'accès, de rectification, d'effacement et d'opposition. Le consentement doit
être libre, spécifique et éclairé. En France, la CNIL contrôle le respect de ces règles.</p>"""

PYTHON = """<h1>Apprendre Python : tutoriel pour débuter</h1>
<p>Python est un langage de programmation apprécié pour sa syntaxe lisible. Pour débuter, installez Python, ouvrez un
terminal et lancez l'interpréteur pour tester vos premières instructions.</p>
<p>Apprenez ensuite les variables, les conditions, les boucles et les fonctions. Les listes et les dictionnaires sont
les structures de données essentielles. Un bon tutoriel Python propose des exercices pratiques à chaque étape.</p>"""

TRAIN = """<h1>Prendre le train entre Paris et Lyon</h1>
<p>Le trajet en train entre Paris et Lyon dure environ deux heures en TGV, de la gare de Lyon à Paris jusqu'à
Lyon Part-Dieu. Plusieurs dizaines de trains circulent chaque jour.</p>
<p>Réservez à l'avance pour obtenir les meilleurs prix. Les trains à bas coût partent parfois de gares
périphériques : vérifiez la gare de départ avant de réserver vos billets.</p>"""

VELO = """<h1>Les bienfaits du vélo pour la santé</h1>
<p>Pratiquer le vélo régulièrement renforce le cœur, améliore l'endurance et réduit le stress. Le vélo sollicite
les muscles des jambes sans traumatiser les articulations.</p>
<p>Trente minutes de vélo par jour suffisent pour constater des effets positifs sur la santé. Le vélo est aussi un
moyen de transport économique et écologique pour les trajets du quotidien.</p>"""

VIDEO_VELO = """<h1>Tutoriel vidéo : régler les freins de son vélo</h1>
<video src='/media/freins-velo.mp4' poster='/img/freins.jpg' title='Régler les freins de son vélo'></video>
<p>Cette vidéo montre comment régler les freins d'un vélo : vérifier l'usure des patins, ajuster la tension du câble
et centrer l'étrier. Un réglage correct des freins est indispensable à votre sécurité.</p>"""

ORPHAN = """<h1>Guide du compostage domestique</h1>
<p>Le compostage permet de transformer les déchets organiques de la cuisine et du jardin en un engrais naturel.
Alternez matières vertes et matières brunes, aérez régulièrement le compost et maintenez une humidité modérée.</p>
<p>Après six à neuf mois, le compost mûr peut être utilisé au potager. Le compostage réduit fortement le volume des
déchets ménagers.</p>"""

SPAM = """<h1>casino casino casino gratuit casino</h1>
<p>casino en ligne casino gratuit casino bonus casino casino casino casino jackpot casino casino gagner casino
casino casino casino casino casino casino casino casino casino casino casino casino casino casino casino casino
casino casino casino casino casino casino voiture hybride casino casino casino casino casino casino casino casino
casino casino casino casino casino casino casino casino casino casino casino casino casino casino casino</p>"""

A_SUPPRIMER = """<h1>Annonce temporaire : vente de vélo d'occasion</h1>
<p>Vends vélo de randonnée d'occasion en très bon état, cadre aluminium, vingt-sept vitesses. Cette annonce est
temporaire et sera retirée une fois le vélo vendu. Contact par le formulaire du site.</p>"""

OM = """<h1>L'Olympique de Marseille remporte le match face à Lyon</h1>
<p>L'Olympique de Marseille a gagné le dernier match contre l'Olympique lyonnais sur le score de deux buts à un,
au stade Vélodrome. Les Marseillais ont pris l'avantage dès la première mi-temps.</p>
<p>Grâce à cette victoire, Marseille remonte à la deuxième place du classement. Le prochain match de l'OM aura lieu
la semaine prochaine à l'extérieur.</p>"""

VE_VENTES = """<h1>Les ventes de voitures électriques progressent en France</h1>
<p>Les immatriculations de voitures électriques ont encore progressé ce mois-ci en France. Les modèles électriques
représentent désormais près d'une voiture neuve sur cinq, tandis que les ventes de voitures hybrides restent stables.</p>
<p>Le développement des bornes de recharge et les aides à l'achat expliquent cette progression.</p>"""

WIN_MAJ = """<h1>Une mise à jour de Windows 11 provoque des coupures Wi-Fi</h1>
<p>Plusieurs utilisateurs signalent des déconnexions du wifi après la dernière mise à jour de Windows 11. Le problème
touche certaines cartes réseau sans fil. Un correctif est attendu ; en attendant, la réinstallation du pilote
précédent permet de réparer la connexion.</p>"""

SITE_A_ARTICLES = {
    "/auto/voiture-hybride-ou-electrique.html": ("Voiture hybride ou électrique : quelle différence ? | Le Carnet Pratique",
        HYBRIDE, "Comparatif entre voiture hybride et voiture électrique : autonomie, recharge, coût d'usage.", "Article"),
    "/informatique/reparer-wifi-windows-11.html": ("Réparer le Wi-Fi sous Windows 11 | Le Carnet Pratique", WIFI,
        "Comment réparer une connexion wifi qui ne fonctionne plus sous Windows 11.", "TechArticle"),
    "/informatique/choisir-pc-gaming-800-euros.html": ("Meilleur PC gaming à moins de 800 euros | Le Carnet Pratique",
        PC_GAMING, "Configuration de PC gaming pour un budget de 800 euros.", "Article"),
    "/marseille/restaurants-marseille.html": ("Les meilleurs restaurants de Marseille | Le Carnet Pratique", RESTOS,
        "Sélection de restaurants à Marseille : Vieux-Port, Panier, Noailles.", "Article"),
    "/histoire/tour-eiffel.html": ("Histoire de la tour Eiffel | Le Carnet Pratique", EIFFEL,
        "La construction et l'histoire de la tour Eiffel à Paris.", "Article"),
    "/cuisine/recette-ratatouille.html": ("Recette de la ratatouille provençale | Le Carnet Pratique", RATATOUILLE,
        "La recette traditionnelle de la ratatouille.", "Recipe"),
    "/sciences/photosynthese.html": ("La photosynthèse expliquée simplement | Le Carnet Pratique", PHOTOSYNTHESE,
        "Définition et fonctionnement de la photosynthèse.", "Article"),
    "/droit/rgpd-explique.html": ("Le RGPD expliqué simplement | Le Carnet Pratique", RGPD,
        "Vos droits sur vos données personnelles avec le RGPD.", "Article"),
    "/informatique/apprendre-python.html": ("Apprendre Python : tutoriel débutant | Le Carnet Pratique", PYTHON,
        "Tutoriel Python pour débuter la programmation.", "TechArticle"),
    "/voyage/train-paris-lyon.html": ("Train Paris Lyon : horaires et conseils | Le Carnet Pratique", TRAIN,
        "Conseils pour voyager en train entre Paris et Lyon.", "Article"),
    "/sport/bienfaits-velo.html": ("Les bienfaits du vélo pour la santé | Le Carnet Pratique", VELO,
        "Pourquoi faire du vélo est bon pour la santé.", "Article"),
    "/video/regler-freins-velo.html": ("Vidéo : régler les freins de son vélo | Le Carnet Pratique", VIDEO_VELO,
        "Tutoriel vidéo pour régler les freins d'un vélo.", "VideoObject"),
}


class FixtureState:
    def __init__(self):
        self.deleted = False
        self.hits: dict[str, int] = {}


def site_a_app(state: FixtureState, site_b_base: str = "") -> web.Application:
    app = web.Application()

    async def handle(request: web.Request) -> web.StreamResponse:
        path = request.path
        state.hits[path] = state.hits.get(path, 0) + 1
        if path == "/robots.txt":
            return web.Response(text="User-agent: *\nDisallow: /prive/\n\nUser-agent: COQORIKOBot\nDisallow: /prive/\n"
                                     "Allow: /\n\nSitemap: /sitemap.xml\n", content_type="text/plain")
        if path == "/sitemap.xml":
            base = f"http://{request.host}"
            urls = ["/compostage-guide.html"] + list(SITE_A_ARTICLES)[:3]
            body = "".join(f"<url><loc>{base}{u}</loc><priority>0.8</priority></url>" for u in urls)
            return web.Response(text=f"<?xml version='1.0'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>{body}</urlset>",
                                content_type="application/xml")
        if path == "/":
            links = "".join(f"<li><a href='{u}'>{t.split(' | ')[0]}</a></li>" for u, (t, *_r) in SITE_A_ARTICLES.items())
            extra = ("<li><a href='/copie/voiture-hybride-copie.html'>Copie</a></li>"
                     "<li><a href='/prive/secret.html'>Privé</a></li><li><a href='/brouillon.html'>Brouillon</a></li>"
                     "<li><a href='/ancienne-page.html'>Ancienne page</a></li><li><a href='/amp/tour-eiffel.html'>AMP</a></li>"
                     "<li><a href='/calendrier?annee=2026'>Calendrier</a></li><li><a href='/spam/casino.html'>Promo</a></li>"
                     "<li><a href='/a-supprimer.html'>Annonce</a></li>"
                     "<li><a href='/auto/voiture-hybride-ou-electrique.html?utm_source=accueil'>Hybride (suivi)</a></li>"
                     f"<li><a href='{site_b_base}/'>Actu Test Hebdo</a></li>")
            body = ("<h1>Le Carnet Pratique</h1><p>Le Carnet Pratique est un site fictif de démonstration utilisé pour "
                    "tester le moteur de recherche COQORIKO. Il rassemble des guides pratiques sur l'automobile, "
                    f"l'informatique, la cuisine, l'histoire et les sciences.</p><ul>{links}{extra}</ul>")
            return web.Response(text=page("Le Carnet Pratique — guides pratiques (site de test)", body,
                                          "Guides pratiques : automobile, informatique, cuisine, histoire, sciences."),
                                content_type="text/html")
        if path in SITE_A_ARTICLES:
            title, body, desc, typ = SITE_A_ARTICLES[path]
            data = {"@context": "https://schema.org", "@type": typ, "headline": title.split(" | ")[0],
                    "datePublished": "2025-03-14T09:00:00+01:00"}
            if typ == "VideoObject":
                data.update({"name": title.split(" | ")[0], "contentUrl": "/media/freins-velo.mp4", "duration": "PT4M30S"})
            return web.Response(text=page(title, body + "<p><a href='/'>Retour à l'accueil</a> · "
                                          "<a href='/sport/bienfaits-velo.html'>Le vélo</a></p>", desc, ld(data)),
                                content_type="text/html", headers={"ETag": f'"{abs(hash(path))}"'})
        if path == "/copie/voiture-hybride-copie.html":
            t, b, d, _ = SITE_A_ARTICLES["/auto/voiture-hybride-ou-electrique.html"]
            return web.Response(text=page(t, b, d), content_type="text/html")
        if path == "/prive/secret.html":
            return web.Response(text=page("Page privée licorne", "<p>Contenu confidentiel : licorne zébrée.</p>"),
                                content_type="text/html")
        if path == "/brouillon.html":
            return web.Response(text=page("Brouillon non publié", "<p>Brouillon contenant le mot girafe mauve. "
                                          "<a href='/compostage-guide.html'>compost</a></p>",
                                          head="<meta name='robots' content='noindex, follow'>"), content_type="text/html")
        if path == "/ancienne-page.html":
            raise web.HTTPMovedPermanently("/histoire/tour-eiffel.html")
        if path == "/amp/tour-eiffel.html":
            t, b, d, _ = SITE_A_ARTICLES["/histoire/tour-eiffel.html"]
            return web.Response(text=page(t + " (AMP)", b + "<p>Version allégée.</p>", d,
                                          head="<link rel='canonical' href='/histoire/tour-eiffel.html'>"),
                                content_type="text/html")
        if path == "/calendrier":
            y = int(request.query.get("annee", "2026"))
            return web.Response(text=page(f"Calendrier {y}", f"<p>Événements de l'année {y}.</p>"
                                          f"<a href='/calendrier?annee={y + 1}'>Année suivante</a>"), content_type="text/html")
        if path == "/spam/casino.html":
            return web.Response(text=page("casino casino casino voiture hybride casino", SPAM), content_type="text/html")
        if path == "/a-supprimer.html":
            if state.deleted:
                return web.Response(status=404, text="introuvable")
            return web.Response(text=page("Vente de vélo d'occasion", A_SUPPRIMER), content_type="text/html")
        if path == "/compostage-guide.html":
            return web.Response(text=page("Guide du compostage domestique | Le Carnet Pratique", ORPHAN,
                                          "Comment réussir son compost à la maison."), content_type="text/html")
        if path == "/favicon.ico":
            png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                                "1f15c4890000000d49444154789c6360f8cfc0f01f0005000201e2213bc60000000049454e44ae426082")
            return web.Response(body=png, content_type="image/png")
        return web.Response(status=404, text="introuvable")

    app.router.add_route("GET", "/{tail:.*}", handle)
    return app


def site_b_app(state: FixtureState, site_a_base: str) -> web.Application:
    app = web.Application()
    articles = {
        "/2026/12/om-victoire-lyon.html": ("L'OM remporte le match contre Lyon | Actu Test Hebdo", OM,
            "Marseille gagne le dernier match face à Lyon.", "2026-12-06T21:00:00+01:00", "/sport/bienfaits-velo.html"),
        "/2026/12/ventes-voitures-electriques.html": ("Ventes de voitures électriques en hausse | Actu Test Hebdo", VE_VENTES,
            "Les ventes de voitures électriques progressent.", "2026-12-02T08:00:00+01:00",
            "/auto/voiture-hybride-ou-electrique.html"),
        "/2026/11/windows-11-mise-a-jour-wifi.html": ("Windows 11 : une mise à jour coupe le Wi-Fi | Actu Test Hebdo",
            WIN_MAJ, "Une mise à jour de Windows 11 provoque des coupures wifi.", "2026-11-20T10:00:00+01:00",
            "/informatique/reparer-wifi-windows-11.html"),
    }

    async def handle(request: web.Request) -> web.StreamResponse:
        path = request.path
        if path == "/robots.txt":
            return web.Response(text="User-agent: *\nAllow: /\n", content_type="text/plain")
        if path == "/":
            links = "".join(f"<li><a href='{u}'>{t.split(' | ')[0]}</a></li>" for u, (t, *_r) in articles.items())
            body = (f"<h1>Actu Test Hebdo</h1><p>Site d'actualités fictif utilisé pour tester COQORIKO News.</p><ul>{links}</ul>"
                    f"<p>Nos guides de référence : <a href='{site_a_base}/auto/voiture-hybride-ou-electrique.html'>voiture "
                    f"hybride ou électrique</a>, <a href='{site_a_base}/informatique/reparer-wifi-windows-11.html'>réparer le "
                    f"wifi sous Windows 11</a>, <a href='{site_a_base}/histoire/tour-eiffel.html'>histoire de la tour Eiffel</a>.</p>")
            return web.Response(text=page("Actu Test Hebdo — actualités (site de test)", body, "Actualités fictives de test."),
                                content_type="text/html")
        if path in articles:
            title, body, desc, date, ref = articles[path]
            data = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": title.split(" | ")[0],
                    "datePublished": date, "dateModified": date}
            head = ld(data) + f"<meta property='og:type' content='article'><meta property='article:published_time' content='{date}'>"
            body += f"<p>À lire aussi : <a href='{site_a_base}{ref}'>notre guide pratique</a>.</p>"
            return web.Response(text=page(title, body, desc, head), content_type="text/html")
        return web.Response(status=404, text="introuvable")

    app.router.add_route("GET", "/{tail:.*}", handle)
    return app
