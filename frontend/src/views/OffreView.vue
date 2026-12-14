<script setup lang="ts">
// Page commerciale « COQORIKO pour votre site ». Contenus de l'offre : src/lib/offre.ts (à valider par l'éditeur).
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import TopBar from '@/components/TopBar.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import Logo from '@/components/Logo.vue'
import Icon from '@/components/Icon.vue'
import { api, ApiError } from '@/lib/api'
import { OFFRE } from '@/lib/offre'
import brand from '@brand/brand.json'

const demo = ref<{ cle: string; nom: string; domaines: string[] } | null>(null)
let script: HTMLScriptElement | null = null
const origine = window.location.origin

onMounted(async () => {
  document.title = 'COQORIKO pour votre site — la recherche de votre site, hébergée en France'
  try { demo.value = (await api<{ demo: typeof demo.value }>('/api/offre')).demo } catch { demo.value = null }
  if (!demo.value) return
  await nextTick()
  script = document.createElement('script')
  script.src = '/widget.js'
  script.dataset.cle = demo.value.cle
  script.dataset.cible = '#demo-widget'
  script.dataset.param = 'non'
  script.dataset.placeholder = `Essayez : rechercher sur ${demo.value.domaines[0]}`
  document.body.appendChild(script)
})
onBeforeUnmount(() => script?.remove())

const AVANTAGES = [
  { icon: 'flag', titre: 'Hébergé en France', texte: `${OFFRE.hebergement}, par un éditeur français. Aucun service américain : ni Google, ni Bing, ni nuage américain.` },
  { icon: 'shield', titre: 'Sans cookie ni pistage', texte: "La recherche ne dépose aucun cookie et ne conserve ni les recherches ni les adresses IP de vos visiteurs." },
  { icon: 'search', titre: 'Seulement vos pages', texte: 'Les résultats proviennent uniquement de vos sites, sous-domaines compris, avec correction orthographique et extraits surlignés.' },
  { icon: 'grid', titre: 'Deux lignes de code', texte: "Un module à coller dans une page, à vos couleurs. Ou un simple lien vers votre page de résultats, sans toucher à votre site." },
]
const ETAPES = [
  { titre: 'Vous nous indiquez vos sites', texte: 'Adresse de votre site, couleur, nombre de visiteurs attendu.' },
  { titre: 'Nous indexons vos pages', texte: 'Notre robot COQORIKOBot explore vos pages publiques dans le respect de votre robots.txt, puis les revisite chaque semaine.' },
  { titre: 'Vous collez deux lignes', texte: 'Le module de recherche apparaît sur votre site. Vos visiteurs trouvent enfin ce qu’ils cherchent.' },
]
const PUBLICS = ['Communes et intercommunalités', 'Départements et régions', 'Établissements publics', 'Entreprises et PME',
  'Associations et fédérations', 'Écoles et universités']
const FAQ = [
  { q: 'Faut-il modifier notre site ?', r: "Non, si vous le souhaitez : un simple lien vers votre page de résultats hébergée suffit. Pour intégrer la recherche dans vos pages, il suffit de coller deux lignes de code, une seule fois. Votre champ de recherche existant peut aussi être relié au module." },
  { q: 'Quelles pages sont indexées ?', r: "Les pages publiques de vos sites, telles que nos robots peuvent les lire, dans le respect de votre fichier robots.txt. Les pages protégées par un mot de passe (intranet) ne sont pas indexées à ce jour." },
  { q: 'Quand nos nouvelles pages apparaissent-elles ?', r: "Nos robots revisitent vos pages chaque semaine. Un fichier sitemap.xml à jour accélère la découverte, et une exploration immédiate peut être demandée après une mise à jour importante." },
  { q: 'Que deviennent les données de nos visiteurs ?', r: "Rien n'est conservé : ni le texte des recherches, ni l'adresse IP, ni cookie. Nous comptons seulement le nombre de recherches par mois, pour la facturation. La recherche n'ajoute donc aucun traceur à votre site." },
  { q: 'Le module s’adapte-t-il à notre charte graphique ?', r: "Il reprend la police et la couleur du texte de votre site, et la couleur principale de votre choix. Il est isolé du reste de la page : il ne modifie pas votre mise en page." },
  { q: 'Que se passe-t-il si nous dépassons le volume prévu ?', r: "Nous vous prévenons et vous proposons la formule adaptée. Aucune facturation surprise." },
  { q: 'Quel engagement ?', r: OFFRE.engagement },
]

const form = ref({ nom: '', organisation: '', email: '', telephone: '', site: '', formule: '', message: '', consentement: false, site_web: '' })
const envoi = ref<'idle' | 'busy' | 'ok'>('idle')
const erreur = ref('')
function choisir(f: string) {
  form.value.formule = f
  document.getElementById('contact')?.scrollIntoView({ behavior: 'smooth' })
}
async function envoyer() {
  erreur.value = ''
  envoi.value = 'busy'
  try {
    await api('/api/contact', { method: 'POST', body: form.value })
    envoi.value = 'ok'
  } catch (e) {
    envoi.value = 'idle'
    erreur.value = e instanceof ApiError && e.status === 429 ? 'Trop de demandes envoyées. Réessayez dans un instant.'
      : e instanceof ApiError && e.message !== 'Saisie invalide.' ? e.message
      : 'Vérifiez les champs : nom, organisation et adresse électronique valide sont nécessaires.'
  }
}
</script>

<template>
  <div class="offre">
    <TopBar />

    <header class="hero">
      <div class="container hero-in">
        <p class="eyebrow"><Logo :height="22" /> <span>pour votre site</span></p>
        <h1>La recherche de votre site,<br><span class="accent">hébergée en France.</span></h1>
        <p class="lead">Offrez à vos visiteurs un moteur de recherche rapide et précis, limité à vos pages,
          sans cookie et sans service américain. Il s'installe en deux lignes de code.</p>
        <div class="ctas">
          <a href="#contact" class="btn btn-primary big">Demander une démonstration</a>
          <a href="#tarifs" class="btn big">Voir les tarifs</a>
        </div>
        <ul class="points">
          <li>✓ Sans cookie</li><li>✓ Hébergé en France</li><li>✓ {{ OFFRE.engagement.split(' :')[0] }}</li>
        </ul>
      </div>
    </header>

    <main>
      <section v-if="demo" class="container sec" aria-labelledby="t-demo">
        <h2 id="t-demo">Essayez maintenant</h2>
        <p class="muted center">Démonstration en direct : ce module cherche uniquement dans
          <b>{{ demo.domaines.join(', ') }}</b>.</p>
        <div class="card demo"><div id="demo-widget" /></div>
      </section>

      <section class="container sec" aria-labelledby="t-pourquoi">
        <h2 id="t-pourquoi">Pourquoi COQORIKO ?</h2>
        <div class="grid4">
          <article v-for="a in AVANTAGES" :key="a.titre" class="card feat">
            <span class="ico"><Icon :name="a.icon" /></span>
            <h3>{{ a.titre }}</h3>
            <p>{{ a.texte }}</p>
          </article>
        </div>
      </section>

      <section class="band" aria-labelledby="t-comment">
        <div class="container sec">
          <h2 id="t-comment">En service en trois étapes</h2>
          <ol class="steps">
            <li v-for="(e, i) in ETAPES" :key="e.titre"><span class="n">{{ i + 1 }}</span>
              <div><h3>{{ e.titre }}</h3><p>{{ e.texte }}</p></div></li>
          </ol>
          <pre class="code" aria-label="Exemple de code à coller"><code>&lt;div id="coqoriko"&gt;&lt;/div&gt;
&lt;script src="{{ origine }}/widget.js" data-cle="votre-clé" defer&gt;&lt;/script&gt;</code></pre>
        </div>
      </section>

      <section class="container sec" aria-labelledby="t-qui">
        <h2 id="t-qui">Pour qui ?</h2>
        <ul class="publics"><li v-for="p in PUBLICS" :key="p">{{ p }}</li></ul>
      </section>

      <section id="tarifs" class="container sec" aria-labelledby="t-tarifs">
        <h2 id="t-tarifs">Tarifs</h2>
        <p class="muted center">{{ OFFRE.mentionPrix }} {{ OFFRE.engagement }}</p>
        <div class="grid3">
          <article v-for="f in OFFRE.formules" :key="f.nom" class="card prix" :class="{ top: f.enAvant }">
            <p v-if="f.enAvant" class="ribbon">Le plus choisi</p>
            <h3>{{ f.nom }}</h3>
            <p class="pour">{{ f.pour }}</p>
            <p class="montant">{{ f.prix }} <span v-if="f.periode">{{ f.periode }}</span></p>
            <ul><li v-for="x in f.inclus" :key="x">{{ x }}</li></ul>
            <button class="btn full" :class="{ 'btn-primary': f.enAvant }" @click="choisir(f.nom)">
              {{ f.prix === 'Sur devis' ? 'Demander un devis' : `Choisir ${f.nom}` }}</button>
          </article>
        </div>
      </section>

      <section class="container sec narrow" aria-labelledby="t-faq">
        <h2 id="t-faq">Questions fréquentes</h2>
        <details v-for="f in FAQ" :key="f.q" class="faq"><summary>{{ f.q }}</summary><p>{{ f.r }}</p></details>
      </section>

      <section id="contact" class="band" aria-labelledby="t-contact">
        <div class="container sec narrow">
          <h2 id="t-contact">Parlons de votre site</h2>
          <p class="muted center">Réponse sous deux jours ouvrés. Démonstration sur vos propres pages, sans engagement.</p>
          <div v-if="envoi === 'ok'" class="card pad merci" role="status">
            <h3>Merci, votre demande est bien reçue.</h3>
            <p>Nous revenons vers vous à l'adresse {{ form.email }}.</p>
          </div>
          <form v-else class="card pad form" @submit.prevent="envoyer">
            <div class="two">
              <div class="field"><label for="c-nom">Nom et prénom *</label>
                <input id="c-nom" v-model="form.nom" class="input" autocomplete="name" minlength="2" maxlength="120" required /></div>
              <div class="field"><label for="c-org">Organisation *</label>
                <input id="c-org" v-model="form.organisation" class="input" autocomplete="organization" minlength="2" maxlength="160" required /></div>
              <div class="field"><label for="c-mail">Adresse électronique *</label>
                <input id="c-mail" v-model="form.email" class="input" type="email" autocomplete="email" maxlength="254" required /></div>
              <div class="field"><label for="c-tel">Téléphone</label>
                <input id="c-tel" v-model="form.telephone" class="input" type="tel" autocomplete="tel" maxlength="30" /></div>
              <div class="field"><label for="c-site">Adresse de votre site</label>
                <input id="c-site" v-model="form.site" class="input" placeholder="www.votre-site.fr" maxlength="300" /></div>
              <div class="field"><label for="c-f">Formule envisagée</label>
                <select id="c-f" v-model="form.formule" class="input"><option value="">Je ne sais pas encore</option>
                  <option v-for="f in OFFRE.formules" :key="f.nom" :value="f.nom">{{ f.nom }}</option></select></div>
            </div>
            <div class="field"><label for="c-msg">Votre message</label>
              <textarea id="c-msg" v-model="form.message" class="input" rows="4" maxlength="3000"
                placeholder="Nombre de sites, nombre de pages, besoins particuliers…" /></div>
            <div class="piege" aria-hidden="true"><label for="c-web">Ne pas remplir</label>
              <input id="c-web" v-model="form.site_web" tabindex="-1" autocomplete="off" /></div>
            <label class="consent"><input v-model="form.consentement" type="checkbox" required />
              <span>J'accepte que ces informations soient utilisées pour répondre à ma demande. Elles ne sont ni
                cédées ni utilisées à d'autres fins, et sont supprimées au plus tard trois ans après notre dernier échange
                (<RouterLink to="/confidentialite">confidentialité</RouterLink>).</span></label>
            <p v-if="erreur" class="alert alert-error" role="alert">{{ erreur }}</p>
            <button class="btn btn-primary big" :disabled="envoi === 'busy'">{{ envoi === 'busy' ? 'Envoi…' : 'Envoyer ma demande' }}</button>
            <p class="muted small">Vous pouvez aussi écrire à <a :href="`mailto:${brand.contactEmail}`">{{ brand.contactEmail }}</a>.</p>
          </form>
        </div>
      </section>
    </main>
    <SiteFooter />
  </div>
</template>

<style scoped>
.offre { min-height: 100dvh; display: flex; flex-direction: column; background: var(--bg); }
main { flex: 1; }
.container { width: min(1120px, 100%); margin: 0 auto; padding: 0 clamp(1rem, 4vw, 2rem); }
.narrow { max-width: 820px; }
.sec { padding-top: clamp(2.5rem, 6vw, 4.5rem); padding-bottom: clamp(2.5rem, 6vw, 4.5rem); }
h2 { font-size: clamp(1.5rem, 3vw, 2rem); text-align: center; margin: 0 0 .6rem; letter-spacing: -.01em; }
h3 { font-size: 1.1rem; margin: 0 0 .4rem; }
.center { text-align: center; margin: 0 auto 2rem; max-width: 60ch; }

.hero { background: linear-gradient(180deg, var(--accent-soft), var(--bg)); border-bottom: 1px solid var(--border); }
.hero-in { padding-top: clamp(2.5rem, 7vw, 5rem); padding-bottom: clamp(2.5rem, 7vw, 4.5rem); text-align: center; }
.eyebrow { display: inline-flex; align-items: center; gap: .5rem; font-weight: 600; color: var(--accent); margin: 0 0 1rem;
  background: var(--surface); border: 1px solid var(--border); border-radius: 999px; padding: .35rem .9rem; }
h1 { font-size: clamp(2rem, 5.5vw, 3.4rem); line-height: 1.1; margin: 0 0 1rem; letter-spacing: -.02em; color: var(--fg); }
.accent { color: var(--accent); }
.lead { font-size: clamp(1.05rem, 2vw, 1.25rem); color: var(--fg-2); max-width: 46rem; margin: 0 auto 1.8rem; }
.ctas { display: flex; gap: .8rem; justify-content: center; flex-wrap: wrap; }
.big { padding: .85rem 1.4rem; font-size: 1.02rem; }
.points { list-style: none; display: flex; gap: .6rem 1.6rem; justify-content: center; flex-wrap: wrap; padding: 0; margin: 1.6rem 0 0;
  color: var(--fg-2); font-weight: 500; }

.demo { padding: clamp(1rem, 3vw, 1.6rem); max-width: 820px; margin: 0 auto; }

.grid4 { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); margin-top: 2rem; }
.feat { padding: 1.4rem; }
.feat p { margin: 0; color: var(--fg-2); }
.ico { display: inline-flex; width: 44px; height: 44px; border-radius: 12px; align-items: center; justify-content: center;
  background: var(--accent-soft); color: var(--accent); margin-bottom: .8rem; }

.band { background: var(--bg-soft); border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); }
.steps { list-style: none; padding: 0; margin: 2rem auto; display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.steps li { display: flex; gap: 1rem; align-items: flex-start; }
.steps p { margin: 0; color: var(--fg-2); }
.n { flex: none; width: 2.2rem; height: 2.2rem; border-radius: 50%; background: var(--accent); color: var(--accent-fg);
  display: grid; place-items: center; font-weight: 700; }
.code { max-width: 760px; margin: 0 auto; background: var(--bleu-nuit); color: #e8edf6; border-radius: var(--radius);
  padding: 1rem 1.2rem; overflow-x: auto; font-size: .9rem; line-height: 1.6; }

.publics { list-style: none; padding: 0; margin: 1.6rem auto 0; display: flex; flex-wrap: wrap; gap: .6rem; justify-content: center; max-width: 820px; }
.publics li { border: 1px solid var(--border-strong); border-radius: 999px; padding: .45rem 1rem; color: var(--fg-2); background: var(--surface); }

.grid3 { display: grid; gap: 1.2rem; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); align-items: stretch; }
.prix { padding: 1.6rem; display: flex; flex-direction: column; position: relative; }
.prix.top { border: 2px solid var(--accent); box-shadow: var(--shadow-lg); }
.ribbon { position: absolute; top: -.8rem; left: 50%; transform: translateX(-50%); margin: 0; background: var(--rouge); color: #fff;
  font-size: .8rem; font-weight: 700; padding: .2rem .8rem; border-radius: 999px; white-space: nowrap; }
.pour { color: var(--muted); margin: 0 0 1rem; min-height: 2.6em; }
.montant { font-size: 2rem; font-weight: 700; margin: 0 0 1rem; color: var(--fg); }
.montant span { font-size: .95rem; font-weight: 500; color: var(--muted); }
.prix ul { list-style: none; padding: 0; margin: 0 0 1.4rem; flex: 1; }
.prix li { padding: .35rem 0 .35rem 1.6rem; position: relative; color: var(--fg-2); }
.prix li::before { content: '✓'; position: absolute; left: 0; color: var(--ok); font-weight: 700; }
.full { width: 100%; justify-content: center; }

.faq { border-bottom: 1px solid var(--border); padding: .4rem 0; }
.faq summary { cursor: pointer; font-weight: 600; padding: .7rem 0; list-style-position: outside; }
.faq p { margin: 0 0 .9rem; color: var(--fg-2); }

.pad { padding: clamp(1.2rem, 3vw, 2rem); }
.form { display: grid; gap: .4rem; }
.two { display: grid; gap: 0 1rem; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
.consent { display: flex; gap: .7rem; align-items: flex-start; font-size: .92rem; color: var(--fg-2); margin: .4rem 0 .8rem; }
.consent input { margin-top: .25rem; width: 1.1rem; height: 1.1rem; flex: none; }
.piege { position: absolute; left: -10000px; width: 1px; height: 1px; overflow: hidden; }
.merci { text-align: center; }
.small { font-size: .88rem; }
</style>
