<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import TopBar from '@/components/TopBar.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import Logo from '@/components/Logo.vue'
import brand from '@brand/brand.json'

const props = defineProps<{ slug: string }>()
const TITLES: Record<string, string> = {
  mission: 'Notre mission', independance: 'Notre indépendance', confidentialite: 'Politique de confidentialité',
  cgu: "Conditions générales d'utilisation", 'mentions-legales': 'Mentions légales', classement: 'Comment fonctionne le classement',
  robot: 'COQORIKOBot, notre robot d’exploration', signalements: 'Signalements et contenus problématiques',
}
const title = computed(() => TITLES[props.slug] || 'Page introuvable')
watchEffect(() => { document.title = `${title.value} — COQORIKO` })
const ua = `Mozilla/5.0 (compatible; ${brand.botName}/${brand.botVersion}; +https://${brand.domain}/robot)`
</script>

<template>
  <div class="page">
    <TopBar />
    <main class="container wrap">
      <RouterLink to="/" class="back" aria-label="Accueil"><Logo :height="30" /></RouterLink>
      <article class="prose">
        <h1>{{ title }}</h1>

        <template v-if="slug === 'mission'">
          <p class="lead">{{ brand.mission }}</p>
          <h2>Pourquoi COQORIKO ?</h2>
          <p>L'accès à l'information passe aujourd'hui presque entièrement par une poignée de moteurs de recherche étrangers.
            COQORIKO construit une alternative française : son propre robot d'exploration, son propre index, son propre
            algorithme de classement et sa propre infrastructure — sans revendre les résultats d'un autre moteur.</p>
          <h2>Nos valeurs</h2>
          <ul><li v-for="v in brand.values" :key="v">{{ v }}</li></ul>
          <h2>Où en sommes-nous ?</h2>
          <p>COQORIKO est en <b>phase de fondation</b>. L'index est encore petit et la qualité des résultats ne peut pas être
            comparée aujourd'hui à celle des grands moteurs mondiaux. Nous mesurons cette qualité de façon objective
            (voir <RouterLink to="/classement">le fonctionnement du classement</RouterLink>) et ne revendiquerons
            aucune équivalence sans preuve mesurable.</p>
          <p><i>{{ brand.signature }}</i></p>
        </template>

        <template v-else-if="slug === 'independance'">
          <p class="lead">Le moteur fonctionne sans dépendre d'une API de recherche, d'un service d'analyse d'audience,
            d'une police distante ou d'un fournisseur d'infrastructure soumis à une juridiction extra-européenne.</p>
          <h2>Ce que nous ne faisons pas</h2>
          <ul>
            <li>Aucun résultat ne provient de Google, Bing ou d'un autre moteur, ni directement ni en cache.</li>
            <li>Aucun outil d'analyse d'audience tiers, aucune police ni bibliothèque chargée depuis un serveur externe.</li>
            <li>Wikipédia est la seule source extérieure interrogée en direct (API publique et gratuite, contenus sous licence
              libre) ; elle est clairement signalée, facultative, et le moteur fonctionne sans elle.</li>
            <li>Aucune API d'intelligence artificielle étrangère : COQORIKO AI fonctionne avec des modèles ouverts exécutés localement, ou en mode extractif sans IA.</li>
          </ul>
          <h2>Ce que nous utilisons</h2>
          <p>Des logiciels libres pouvant être exécutés de façon autonome (Python, PostgreSQL, Vue.js…). Chaque dépendance
            est inventoriée avec son pays d'origine, sa licence, sa gouvernance et ses possibilités de remplacement dans
            notre registre des dépendances (fichier <code>docs/DEPENDENCIES.md</code> du projet).</p>
          <h2>Sources de pages</h2>
          <p>L'index est constitué par le robot COQORIKOBot, qui respecte robots.txt. Il peut être complété par des pages
            déjà collectées par des projets ouverts, toujours vérifiées contre le robots.txt actuel du site :
            l'archive publique <a href="https://commoncrawl.org" rel="noopener noreferrer">Common Crawl</a>, et le jeu de
            données <a href="https://huggingface.co/datasets/HuggingFaceFW/fineweb-2" rel="noopener noreferrer">FineWeb-2</a>
            (Hugging Face, licence <a href="https://opendatacommons.org/licenses/by/1-0/" rel="noopener noreferrer license">ODC-By 1.0</a>),
            lui-même issu de Common Crawl. Les articles de Wikipédia (CC BY-SA 4.0) sont interrogés en direct.</p>
          <p>Pour les publications de presse (droit voisin des éditeurs, articles L211-3-1 et L218-2 du code de la
            propriété intellectuelle), COQORIKO n'affiche que le titre, le lien et un très court extrait ; leurs images
            ne sont pas reprises et leurs textes ne servent pas aux réponses de COQORIKO AI.</p>
          <h2>Ce que nous ne prétendons pas</h2>
          <p>Une souveraineté matérielle absolue n'existe pas : les serveurs, processeurs et systèmes d'exploitation
            reposent sur des chaînes industrielles mondiales. Notre engagement porte sur l'indépendance opérationnelle :
            aucun service étranger indispensable au fonctionnement du moteur, hébergement prévu en France chez un
            fournisseur sous contrôle français.</p>
        </template>

        <template v-else-if="slug === 'confidentialite'">
          <p class="lead">Vos recherches vous appartiennent. Ce document décrit précisément les données traitées par
            l'instance COQORIKO que vous utilisez.</p>
          <h2>Recherches</h2>
          <ul>
            <li>Aucun compte n'est nécessaire. Aucun identifiant publicitaire, aucune empreinte de navigateur, aucun profil.</li>
            <li>Le texte de vos recherches n'est <b>pas enregistré</b>. Seules des statistiques agrégées par heure sont conservées :
              nombre de recherches, nombre de recherches sans résultat et distribution des temps de réponse.</li>
            <li>Votre adresse IP est utilisée en mémoire, sous forme pseudonymisée et renouvelée à chaque redémarrage, uniquement
              pour limiter les abus (limitation de débit). Elle n'est pas écrite en base de données. Les journaux du serveur
              web frontal doivent être configurés en conséquence (voir la documentation de déploiement).</li>
          </ul>
          <h2>Cookies et stockage local</h2>
          <p>Aucun cookie n'est déposé lors de la recherche. Vos préférences (thème, langue, nombre de résultats) sont
            conservées dans le stockage local de votre navigateur et ne sont jamais transmises. Seule la console
            d'administration utilise un cookie de session strictement nécessaire.</p>
          <h2>Images des résultats</h2>
          <p>Dans l'onglet Images, les vignettes sont chargées depuis les sites d'origine, sans référent : ces sites
            peuvent voir votre adresse IP mais pas votre recherche. Vous pouvez désactiver ce chargement dans les
            <RouterLink to="/parametres">paramètres</RouterLink>.</p>
          <h2>Articles de Wikipédia</h2>
          <p>Pour compléter son index, COQORIKO interroge en direct l'API publique de Wikipédia (fondation Wikimédia).
            La requête part du serveur COQORIKO, pas de votre navigateur : Wikimédia reçoit le texte de la recherche, mais
            ni votre adresse IP ni vos cookies. Les vignettes sont relayées par le serveur pour la même raison. Rien n'est
            conservé au-delà de quelques minutes en mémoire. L'administrateur de l'instance peut désactiver cette source
            (<code>COQORIKO_WIKIPEDIA=0</code>).</p>
          <h2>Recherche intégrée à d'autres sites</h2>
          <p>Certains sites (mairies, entreprises, associations) proposent une recherche fournie par COQORIKO, sous la
            forme d'un module intégré à leurs pages ou d'une page de résultats hébergée. Les mêmes règles s'appliquent :
            aucun cookie, aucun stockage local, texte des recherches non enregistré. Seul le nombre de recherches du mois
            est compté pour chaque site client, sans aucune donnée sur les visiteurs.</p>
          <h2>Demandes de contact professionnelles</h2>
          <p>Le formulaire de la page « COQORIKO pour votre site » enregistre les informations que vous saisissez (nom,
            organisation, adresse électronique, téléphone et site facultatifs, message) pour répondre à votre demande.
            Elles ne sont ni cédées ni utilisées à d'autres fins, et sont supprimées au plus tard trois ans après le
            dernier échange, ou plus tôt sur simple demande.</p>
          <h2>Signalements et demandes</h2>
          <p>Les signalements et demandes de déréférencement contiennent les informations que vous saisissez (URL, motif,
            et éventuellement une adresse électronique pour vous répondre). Elles sont conservées le temps du traitement.</p>
          <h2>Vos droits</h2>
          <p>Conformément au RGPD, vous disposez de droits d'accès, de rectification, d'effacement, d'opposition et de
            limitation. Contact : <a :href="`mailto:${brand.contactEmail}`">{{ brand.contactEmail }}</a>.
            Vous pouvez saisir la CNIL.</p>
          <p class="note">Document de travail : la conformité juridique complète de ce texte doit être validée par un
            professionnel avant tout lancement public.</p>
        </template>

        <template v-else-if="slug === 'cgu'">
          <p class="note">Projet de conditions générales — à valider juridiquement avant le lancement public.</p>
          <h2>1. Objet</h2><p>COQORIKO met à disposition un service gratuit de recherche d'informations publiées sur Internet.</p>
          <h2>2. Accès</h2><p>Le service est accessible sans compte. L'éditeur peut limiter l'accès en cas d'usage abusif
            (requêtes automatisées massives, tentative d'atteinte à la sécurité).</p>
          <h2>3. Résultats</h2><p>Les résultats sont produits automatiquement à partir de pages publiques explorées par
            COQORIKOBot. COQORIKO ne contrôle pas le contenu des sites référencés et ne garantit ni l'exactitude, ni
            l'exhaustivité, ni l'actualité des informations. Les réponses de COQORIKO AI peuvent contenir des erreurs :
            consultez toujours les sources citées.</p>
          <h2>4. Usage de l'API</h2><p>L'API publique est soumise à une limitation de débit. Toute réutilisation commerciale
            à grande échelle nécessite un accord préalable.</p>
          <h2>5. Propriété intellectuelle</h2><p>La marque et les logos COQORIKO sont réservés. Les extraits affichés
            restent la propriété de leurs auteurs ; ils sont courts et renvoient toujours vers la source originale.</p>
          <h2>6. Droit applicable</h2><p>Droit français.</p>
        </template>

        <template v-else-if="slug === 'mentions-legales'">
          <p class="note">Informations à compléter par l'éditeur avant toute mise en ligne publique (obligation légale,
            loi n° 2004-575 du 21 juin 2004).</p>
          <ul>
            <li><b>Éditeur :</b> [raison sociale, forme juridique, capital, adresse du siège, RCS] — à compléter</li>
            <li><b>Directeur de la publication :</b> [nom] — à compléter</li>
            <li><b>Contact :</b> <a :href="`mailto:${brand.contactEmail}`">{{ brand.contactEmail }}</a> (adresse provisoire)</li>
            <li><b>Hébergeur :</b> [nom, adresse et téléphone de l'hébergeur français retenu] — à compléter</li>
          </ul>
          <p>Police de caractères : Inter, © The Inter Project Authors, licence SIL Open Font License 1.1, servie localement.</p>
        </template>

        <template v-else-if="slug === 'classement'">
          <p class="lead">COQORIKO Rank est un algorithme propriétaire, configurable et explicable. Aucun intérêt
            commercial ou politique n'intervient dans le classement naturel.</p>
          <h2>Les signaux utilisés</h2>
          <ul>
            <li><b>Pertinence lexicale</b> — BM25F multi-champs : titre, description, texte des liens pointant vers la page, adresse et contenu.</li>
            <li><b>Couverture et proximité</b> — présence de tous les termes, expression exacte, proximité des mots.</li>
            <li><b>Autorité</b> — analyse du graphe des liens entre pages et entre sites (les liens internes comptent moins).</li>
            <li><b>Qualité</b> — richesse et structure du contenu ; pénalités pour le bourrage de mots-clés, les fermes de liens et le spam.</li>
            <li><b>Fraîcheur</b> — date de publication, avec un poids renforcé pour les recherches d'actualité.</li>
            <li><b>Intention</b> — informationnelle, navigationnelle, commerciale, transactionnelle, locale, technique, éducative ou actualité.</li>
            <li><b>Diversité</b> — un même site ne peut pas monopoliser les premières positions.</li>
          </ul>
          <h2>Compréhension de la requête</h2>
          <p>Correction orthographique fondée sur le vocabulaire réellement indexé, tolérance aux accents et aux pluriels,
            synonymes issus d'une liste linguistique publiée, et opérateurs avancés :
            <code>site:</code>, <code>-site:</code>, <code>filetype:</code>, <code>before:</code>, <code>after:</code>,
            <code>intitle:</code>, <code>inurl:</code>, <code>lang:</code>, <code>"expression exacte"</code> et <code>-mot</code>.</p>
          <h2>Évaluation</h2>
          <p>Chaque modification de l'algorithme est évaluée sur des jeux de requêtes jugées (NDCG@10, MRR, précision,
            rappel, latence) et un test de non-régression bloque toute dégradation silencieuse.</p>
          <h2>Ce que nous ne faisons pas</h2>
          <p>Aucun positionnement payant dans les résultats naturels. Une soumission d'URL ne garantit ni l'indexation ni
            une meilleure position. Tout contenu sponsorisé futur sera clairement identifié.</p>
        </template>

        <template v-else-if="slug === 'robot'">
          <p class="lead">COQORIKOBot explore les pages web publiques afin de construire l'index du moteur de recherche COQORIKO.</p>
          <h2>Identité</h2>
          <p>User-Agent : <code>{{ ua }}</code></p>
          <p>Le jeton à utiliser dans robots.txt est <code>COQORIKOBot</code>.</p>
          <h2>Règles d'exploration</h2>
          <ul>
            <li>Respect strict de <code>robots.txt</code> (RFC 9309), y compris <code>Crawl-delay</code> ; en cas d'erreur serveur sur robots.txt, le robot s'abstient.</li>
            <li>Respect des directives <code>noindex</code>, <code>nofollow</code>, <code>nosnippet</code> (balise meta ou en-tête <code>X-Robots-Tag</code>) et des URL canoniques.</li>
            <li>Une seule connexion à la fois par site, avec un délai minimal entre deux requêtes ; ralentissement automatique en cas de réponse 429 ou 503.</li>
            <li>Jamais de contournement de CAPTCHA, de paywall, d'authentification ou d'interdiction d'exploration.</li>
            <li>Aucun code JavaScript récupéré n'est exécuté.</li>
          </ul>
          <h2>Limiter ou bloquer COQORIKOBot</h2>
          <pre>User-agent: COQORIKOBot
Disallow: /prive/
Crawl-delay: 5</pre>
          <p>Pour bloquer entièrement le robot :</p>
          <pre>User-agent: COQORIKOBot
Disallow: /</pre>
          <p>Pour empêcher l'indexation d'une page tout en autorisant son exploration : <code>&lt;meta name="robots" content="noindex"&gt;</code>
            ou <code>&lt;meta name="coqorikobot" content="noindex"&gt;</code>.</p>
          <h2>Suppression et contact</h2>
          <p>Les pages devenues inaccessibles (404/410) sont retirées de l'index lors de la réexploration. Pour un retrait
            plus rapide, utilisez le <RouterLink to="/dereferencement">formulaire de déréférencement</RouterLink>.
            Contact technique : <a :href="`mailto:${brand.contactEmail}`">{{ brand.contactEmail }}</a>.</p>
        </template>

        <template v-else-if="slug === 'signalements'">
          <p class="lead">Vous pouvez signaler tout résultat problématique directement depuis la page de résultats,
            via le bouton « ⋮ » à droite de chaque résultat.</p>
          <h2>Motifs</h2>
          <ul><li>Spam ou contenu artificiel</li><li>Site dangereux ou malveillant</li><li>Contenu trompeur</li>
            <li>Contenu illicite</li><li>Information obsolète</li><li>Atteinte à la vie privée</li></ul>
          <h2>Traitement</h2>
          <p>Chaque signalement est examiné par l'équipe depuis la console d'administration. Les décisions sont journalisées.
            Pour demander le retrait d'une page vous concernant (droit à l'oubli, RGPD), utilisez le
            <RouterLink to="/dereferencement">formulaire de déréférencement</RouterLink>.</p>
        </template>

        <template v-else>
          <p>Cette page n'existe pas. <RouterLink to="/">Retour à l'accueil</RouterLink></p>
        </template>
      </article>
    </main>
    <SiteFooter />
  </div>
</template>

<style scoped>
.page { min-height: 100dvh; display: flex; flex-direction: column; }
.wrap { flex: 1; padding: 1rem 0 4rem; }
.back { display: inline-block; margin: .5rem 0 2rem; }
.lead { font-size: 1.15rem; color: var(--fg) !important; }
.note { background: var(--accent-soft); border-radius: 12px; padding: .7rem 1rem; font-size: .92rem; }
</style>
