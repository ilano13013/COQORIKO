<script setup lang="ts">
// Pages : déréférencement, paramètres, webmaster.
import { computed, ref, watchEffect } from 'vue'
import TopBar from '@/components/TopBar.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import Logo from '@/components/Logo.vue'
import { api, ApiError } from '@/lib/api'
import { prefs } from '@/lib/prefs'

const props = defineProps<{ slug: 'dereferencement' | 'parametres' | 'webmaster' }>()
const title = computed(() => ({ dereferencement: 'Demande de déréférencement', parametres: 'Paramètres', webmaster: 'COQORIKO Webmaster' }[props.slug]))
watchEffect(() => { document.title = `${title.value} — COQORIKO` })

const rm = ref({ url: '', email: '', legal_basis: 'rgpd', details: '' })
const sub = ref('')
const msg = ref('')
const err = ref('')
async function send(path: string, body: unknown) {
  msg.value = ''; err.value = ''
  try { msg.value = (await api<{ message: string }>(path, { method: 'POST', body })).message }
  catch (e) { err.value = e instanceof ApiError ? e.message : 'Envoi impossible.' }
}
</script>
<template>
  <div class="page">
    <TopBar />
    <main class="container wrap">
      <RouterLink to="/" class="back" aria-label="Accueil"><Logo :height="30" /></RouterLink>
      <div class="prose">
        <h1>{{ title }} <span v-if="slug === 'webmaster'" class="badge badge-beta">Bêta</span></h1>
        <p v-if="msg" class="alert alert-ok" role="status">{{ msg }}</p>
        <p v-if="err" class="alert alert-error" role="alert">{{ err }}</p>

        <form v-if="slug === 'dereferencement'" class="card form" @submit.prevent="send('/api/removal', rm)">
          <p>Demandez le retrait d'une page des résultats de COQORIKO (atteinte à la vie privée, droit à l'oubli, contenu
            illicite…). Les demandes sont examinées individuellement.</p>
          <div class="field"><label for="u">Adresse de la page (URL)</label><input id="u" v-model="rm.url" class="input" type="url" required maxlength="2048" /></div>
          <div class="field"><label for="b">Motif</label>
            <select id="b" v-model="rm.legal_basis" class="input"><option value="rgpd">Données personnelles (RGPD)</option>
              <option value="illicite">Contenu manifestement illicite</option><option value="droit-auteur">Droit d'auteur</option>
              <option value="autre">Autre</option></select></div>
          <div class="field"><label for="d">Explications</label><textarea id="d" v-model="rm.details" class="input" rows="5" maxlength="5000" required /></div>
          <div class="field"><label for="e">Adresse électronique pour la réponse (facultatif)</label><input id="e" v-model="rm.email" class="input" type="email" maxlength="254" /></div>
          <button class="btn btn-primary">Envoyer la demande</button>
        </form>

        <section v-else-if="slug === 'parametres'" class="card form">
          <p class="muted">Ces réglages sont enregistrés uniquement dans votre navigateur.</p>
          <div class="field"><label for="th">Thème</label>
            <select id="th" v-model="prefs.theme" class="input"><option value="light">Clair</option><option value="dark">Sombre</option></select></div>
          <div class="field"><label for="la">Langue de l'interface</label>
            <select id="la" v-model="prefs.lang" class="input"><option value="fr">Français</option><option value="en">English</option></select></div>
          <div class="field"><label for="rl">Langue des résultats</label>
            <select id="rl" v-model="prefs.resultLang" class="input"><option value="">Toutes</option><option value="fr">Français</option><option value="en">English</option></select></div>
          <div class="field"><label for="pp">Résultats par page</label>
            <select id="pp" v-model.number="prefs.perPage" class="input"><option :value="10">10</option><option :value="20">20</option><option :value="30">30</option></select></div>
          <label class="check"><input v-model="prefs.newTab" type="checkbox" /> Ouvrir les résultats dans un nouvel onglet</label>
          <label class="check"><input v-model="prefs.showImages" type="checkbox" /> Afficher les vignettes d'images (chargées depuis les sites d'origine)</label>
        </section>

        <template v-else>
          <p>COQORIKO Webmaster aide les propriétaires de sites à comprendre et gérer leur présence dans COQORIKO. Cette
            première version permet de proposer une URL au robot ; la vérification de propriété, l'état d'indexation et
            les statistiques agrégées sont prévus dans la feuille de route.</p>
          <form class="card form" @submit.prevent="send('/api/submit-url', { url: sub })">
            <div class="field"><label for="s">Proposer une URL à COQORIKOBot</label><input id="s" v-model="sub" class="input" type="url" required maxlength="2048" placeholder="https://www.exemple.fr/page" /></div>
            <button class="btn btn-primary">Proposer</button>
            <p class="muted small">Une soumission ne garantit ni l'indexation ni une meilleure position. Les règles robots.txt du site s'appliquent.</p>
          </form>
          <h2>Documentation</h2>
          <ul><li><RouterLink to="/robot">Fonctionnement de COQORIKOBot et règles robots.txt</RouterLink></li>
            <li><RouterLink to="/classement">Fonctionnement du classement</RouterLink></li>
            <li><a href="/api/docs">Documentation de l'API (OpenAPI)</a></li></ul>
        </template>
      </div>
    </main>
    <SiteFooter />
  </div>
</template>
<style scoped>
.page { min-height: 100dvh; display: flex; flex-direction: column; }
.wrap { flex: 1; padding: 1rem 0 4rem; }
.back { display: inline-block; margin: .5rem 0 2rem; }
.form { padding: 1.4rem; margin-bottom: 1.5rem; }
.check { display: flex; gap: .6rem; align-items: center; margin: .6rem 0; }
.small { font-size: .82rem; }
h1 .badge { vertical-align: middle; }
</style>
