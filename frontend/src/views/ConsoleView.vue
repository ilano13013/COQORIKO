<script setup lang="ts">
// COQORIKO Console — toutes les valeurs affichées proviennent de l'API (données réelles).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Logo from '@/components/Logo.vue'
import BarChart from '@/components/BarChart.vue'
import { api, ApiError, formatDate, setCsrf } from '@/lib/api'
import { prefs, toggleTheme } from '@/lib/prefs'

type Any = Record<string, any>
const me = ref<{ username: string; role: string } | null>(null)
const checking = ref(true)
const login = ref({ username: '', password: '', totp: '' })
const loginErr = ref('')
const tab = ref('apercu')
const m = ref<Any | null>(null)
const ts = ref<Any[]>([])
const flash = ref('')
const err = ref('')
let timer: number | undefined

const TABS = [['apercu', 'Vue d’ensemble'], ['robot', 'Robot'], ['classement', 'Classement'], ['signalements', 'Signalements'],
  ['espaces', 'Espaces clients'], ['journaux', 'Journaux'], ['admin', 'Administration']]

async function act<T>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> {
  err.value = ''; flash.value = ''
  try { const r = await fn(); if (ok) flash.value = ok; return r }
  catch (e) { err.value = e instanceof ApiError ? e.message : 'Erreur inattendue.'; if (e instanceof ApiError && e.status === 401) me.value = null }
}
async function refresh() {
  if (!me.value) return
  const [mm, tt] = await Promise.all([api<Any>('/api/admin/metrics'), api<Any>('/api/admin/timeseries', { params: { hours: 48 } })]).catch(() => [null, null])
  if (mm) m.value = mm
  if (tt) ts.value = tt.heures
}
onMounted(async () => {
  try { const r = await api<Any>('/api/admin/me'); me.value = r as any; setCsrf(r.csrf) } catch { me.value = null }
  checking.value = false
  timer = window.setInterval(refresh, 15000)
})
onBeforeUnmount(() => window.clearInterval(timer))
watch(me, (v) => { if (v) { refresh(); loadTab() } })
watch(tab, () => loadTab())

async function doLogin() {
  loginErr.value = ''
  try {
    const r = await api<Any>('/api/admin/login', { method: 'POST', body: login.value })
    setCsrf(r.csrf); me.value = { username: r.username, role: r.role }; login.value = { username: '', password: '', totp: '' }
  } catch (e) { loginErr.value = e instanceof ApiError ? e.message : 'Connexion impossible.' }
}
async function logout() { await act(() => api('/api/admin/logout', { method: 'POST' })); me.value = null }

const chartCrawl = computed(() => ts.value.map((h) => ({ label: new Date(h.t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit' }) + 'h', value: h.explorees })))
const chartSearch = computed(() => ts.value.map((h) => ({ label: new Date(h.t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit' }) + 'h', value: h.recherches })))
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${(v * 100).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} %`)
const n = (v: number | null | undefined) => (v === null || v === undefined ? '—' : Number(v).toLocaleString('fr-FR'))

// ---- onglets
const seeds = ref('')
const cfg = ref<Any>({})
const domains = ref<Any[]>([])
const weights = ref<Any | null>(null)
const draft = ref<Record<string, number>>({})
const evalRes = ref<Any | null>(null)
const explainQ = ref('')
const explainRes = ref<Any | null>(null)
const reports = ref<Any[]>([])
const removals = ref<Any[]>([])
const crawlLog = ref<Any[]>([])
const audit = ref<Any[]>([])
const users = ref<Any[]>([])
const backups = ref<Any[]>([])
const newUser = ref({ username: '', password: '', role: 'operator' })
const created = ref<Any | null>(null)
const espaces = ref<Any[]>([])
const espCode = ref<Any | null>(null)
const demoCle = ref<string | null>(null)
const contacts = ref<Any[]>([])
const contactFiltre = ref('actives')
const newEsp = ref({ nom: '', domaines: '', origines: '', couleur: '#002395', quota: 0 })
const lines = (v: string) => v.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean)
const origin = window.location.origin
const widgetCode = (e: Any) => `<div id="coqoriko"></div>\n<script src="${origin}/widget.js" data-cle="${e.cle}" defer><\/script>`

async function loadTab() {
  if (!me.value) return
  const t = tab.value
  if (t === 'robot') {
    cfg.value = (await act(() => api<Any>('/api/admin/crawler/config'))) || {}
    domains.value = (await act(() => api<Any>('/api/admin/domains')))?.domaines || []
  } else if (t === 'classement') {
    weights.value = (await act(() => api<Any>('/api/admin/rank/weights'))) || null
    if (weights.value) draft.value = { ...weights.value.actuels }
  } else if (t === 'signalements') {
    reports.value = (await act(() => api<Any>('/api/admin/reports')))?.signalements || []
    if (me.value.role !== 'viewer') removals.value = (await act(() => api<Any>('/api/admin/removals')))?.demandes || []
  } else if (t === 'espaces') {
    espaces.value = (await act(() => api<Any>('/api/admin/espaces')))?.espaces || []
    demoCle.value = (await act(() => api<Any>('/api/admin/offre/demo')))?.demo_cle ?? null
    if (can('operator')) contacts.value = (await act(() => api<Any>('/api/admin/contacts', { params: { statut: contactFiltre.value } })))?.demandes || []
  } else if (t === 'journaux') {
    crawlLog.value = (await act(() => api<Any>('/api/admin/logs/crawl', { params: { limit: 200 } })))?.journal || []
    if (me.value.role === 'admin') audit.value = (await act(() => api<Any>('/api/admin/logs/audit')))?.journal || []
  } else if (t === 'admin' && me.value.role === 'admin') {
    users.value = (await act(() => api<Any>('/api/admin/users')))?.utilisateurs || []
    backups.value = (await act(() => api<Any>('/api/admin/backups')))?.sauvegardes || []
  }
}
const crawler = (a: string) => act(() => api(`/api/admin/crawler/${a}`, { method: 'POST' }), `Robot : ${a}`).then(refresh)
async function addSeeds() {
  const urls = seeds.value.split(/\s+/).filter(Boolean)
  const r = await act(() => api<Any>('/api/admin/seeds', { method: 'POST', body: { urls } }))
  if (r) { flash.value = `${r.recues} URL reçues, ${r.nouvelles} nouvelles.`; seeds.value = '' }
}
const saveCfg = () => act(() => api('/api/admin/crawler/config', { method: 'PUT', body: cfg.value }), 'Configuration enregistrée (appliquée sous 30 s).')
const setDomain = (d: string, body: Any) => act(() => api(`/api/admin/domains/${encodeURIComponent(d)}`, { method: 'POST', body }), 'Domaine mis à jour.').then(loadTab)
const saveWeights = () => act(() => api('/api/admin/rank/weights', { method: 'PUT', body: { weights: draft.value } }), 'Pondérations enregistrées.').then(loadTab)
const recompute = () => act(() => api<Any>('/api/admin/rank/recompute', { method: 'POST' })).then((r) => r && (flash.value = `Autorité recalculée : ${r.documents} documents, ${r.liens} liens en ${r.duree_s} s.`))
async function evaluate() { evalRes.value = (await act(() => api<Any>('/api/admin/rank/evaluate', { method: 'POST', body: { weights: draft.value } }))) || null }
async function explain() { explainRes.value = (await act(() => api<Any>('/api/admin/explain', { params: { q: explainQ.value } }))) || null }
const setReport = (id: number, status: string) => act(() => api(`/api/admin/reports/${id}`, { method: 'POST', body: { status } })).then(loadTab)
const decide = (id: number, action: string) => act(() => api(`/api/admin/removals/${id}`, { method: 'POST', body: { action } }), 'Décision enregistrée.').then(loadTab)
const backup = () => act(() => api<Any>('/api/admin/backup', { method: 'POST' })).then((r) => { if (r) flash.value = `Sauvegarde ${r.fichier} (${r.taille_mo} Mo).`; loadTab() })
async function addUser() { created.value = (await act(() => api<Any>('/api/admin/users', { method: 'POST', body: newUser.value }))) || null; loadTab() }
const delUser = (id: number) => act(() => api(`/api/admin/users/${id}`, { method: 'DELETE' })).then(loadTab)
async function addEsp() {
  const e = newEsp.value
  const r = await act(() => api<Any>('/api/admin/espaces', { method: 'POST', body: {
    nom: e.nom, domaines: lines(e.domaines), origines: e.origines.trim() ? lines(e.origines) : null,
    couleur: e.couleur, quota_mensuel: Number(e.quota) || 0 } }), 'Espace créé.')
  if (r) { espCode.value = r; newEsp.value = { nom: '', domaines: '', origines: '', couleur: '#002395', quota: 0 }; loadTab() }
}
const putEsp = (id: number, body: Any, ok: string) => act(() => api<Any>(`/api/admin/espaces/${id}`, { method: 'PUT', body }), ok)
  .then((r) => { if (r && espCode.value?.id === id) espCode.value = r; loadTab() })
const exploreEsp = (id: number) => act(() => api<Any>(`/api/admin/espaces/${id}/explorer`, { method: 'POST' }))
  .then((r) => { if (r) flash.value = `${r.recues} page(s) d'accueil mises en tête de la file du robot.` })
async function delEsp(e: Any) {
  if (!window.confirm(`Supprimer l'espace « ${e.nom} » ? Sa clé cessera de fonctionner.`)) return
  await act(() => api(`/api/admin/espaces/${e.id}`, { method: 'DELETE' }), 'Espace supprimé.')
  if (espCode.value?.id === e.id) espCode.value = null
  loadTab()
}
const setDemo = (id: number | null) => act(() => api(`/api/admin/offre/demo`, { method: 'PUT', body: { espace_id: id } }),
  id === null ? 'Démonstration retirée de la page commerciale.' : 'Démonstration de la page commerciale mise à jour.').then(loadTab)
const setContact = (id: number, statut: string) => act(() => api(`/api/admin/contacts/${id}`, { method: 'POST', body: { statut } })).then(loadTab)
async function delContact(c: Any) {
  if (!window.confirm(`Supprimer définitivement la demande de ${c.nom} (${c.organisation}) ?`)) return
  await act(() => api(`/api/admin/contacts/${c.id}`, { method: 'DELETE' }), 'Demande supprimée.')
  loadTab()
}
watch(contactFiltre, () => loadTab())
const copy = (text: string) => navigator.clipboard?.writeText(text).then(() => { flash.value = 'Copié.' })
const can = (r: string) => !!me.value && ({ viewer: 0, operator: 1, admin: 2 } as Any)[me.value.role] >= ({ viewer: 0, operator: 1, admin: 2 } as Any)[r]
</script>

<template>
  <div class="console">
    <header class="hdr">
      <RouterLink to="/" aria-label="Accueil"><Logo :height="30" /></RouterLink>
      <span class="title">Console</span>
      <div class="sp" />
      <button class="btn btn-sm btn-ghost" @click="toggleTheme">{{ prefs.theme === 'dark' ? 'Thème clair' : 'Thème sombre' }}</button>
      <template v-if="me"><span class="muted small">{{ me.username }} · {{ me.role }}</span>
        <button class="btn btn-sm" @click="logout">Déconnexion</button></template>
    </header>

    <main v-if="checking" class="center muted">Chargement…</main>
    <main v-else-if="!me" class="center">
      <form class="card login" @submit.prevent="doLogin">
        <h1>Connexion administrateur</h1>
        <div class="field"><label for="u">Identifiant</label><input id="u" v-model="login.username" class="input" autocomplete="username" required /></div>
        <div class="field"><label for="p">Mot de passe</label><input id="p" v-model="login.password" class="input" type="password" autocomplete="current-password" required /></div>
        <div class="field"><label for="t">Code de vérification (application TOTP)</label>
          <input id="t" v-model="login.totp" class="input" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" /></div>
        <p v-if="loginErr" class="alert alert-error" role="alert">{{ loginErr }}</p>
        <button class="btn btn-primary full">Se connecter</button>
        <p class="muted small">Création du premier compte : <code>python -m coqoriko admin-create &lt;identifiant&gt;</code></p>
      </form>
    </main>

    <main v-else class="body">
      <nav class="tabs" role="tablist">
        <button v-for="[k, l] in TABS" :key="k" role="tab" :aria-selected="tab === k" class="tab" :class="{ on: tab === k }" @click="tab = k">{{ l }}</button>
      </nav>
      <p v-if="flash" class="alert alert-ok" role="status">{{ flash }}</p>
      <p v-if="err" class="alert alert-error" role="alert">{{ err }}</p>

      <section v-if="tab === 'apercu' && m">
        <div class="kpis">
          <div class="kpi card"><span>Pages indexées</span><b class="num">{{ n(m.index.documents) }}</b><small>{{ n(m.index.domaines) }} domaines</small></div>
          <div class="kpi card"><span>Explorées (24 h)</span><b class="num">{{ n(m.robot.pages_explorees_24h) }}</b><small>réussite {{ pct(m.robot.taux_reussite_24h) }} · erreurs {{ pct(m.robot.taux_erreur_24h) }}</small></div>
          <div class="kpi card"><span>En attente</span><b class="num">{{ n(m.robot.frontiere.pending || 0) }}</b><small>{{ n(m.robot.decouvertes_24h) }} découvertes (24 h)</small></div>
          <div class="kpi card"><span>Latence recherche P95</span><b class="num">{{ m.recherche.p95_ms ?? '—' }}<small v-if="m.recherche.p95_ms !== null"> ms</small></b><small>P50 {{ m.recherche.p50_ms ?? '—' }} · P99 {{ m.recherche.p99_ms ?? '—' }} ms</small></div>
          <div class="kpi card"><span>Recherches (24 h)</span><b class="num">{{ n(m.recherche.recherches_24h) }}</b><small>sans résultat {{ pct(m.recherche.taux_sans_resultat_24h) }}</small></div>
          <div class="kpi card"><span>Robot</span><b :class="m.robot.etat === 'running' ? 'ok' : 'warn'">{{ { running: 'En marche', paused: 'En pause', stopped: 'Arrêté' }[m.robot.etat as string] }}</b>
            <small>{{ m.robot.integre_au_serveur ? 'intégré au serveur' : 'processus séparé ou inactif' }}</small></div>
        </div>
        <div class="charts">
          <BarChart title="Pages explorées par heure (48 h)" :points="chartCrawl" />
          <BarChart title="Recherches par heure (48 h)" :points="chartSearch" />
        </div>
        <div class="grid2">
          <div class="card pad"><h2>Index</h2><table class="table"><tbody>
            <tr><td>Termes distincts</td><td class="num">{{ n(m.index.termes) }}</td></tr><tr><td>Liens</td><td class="num">{{ n(m.index.liens) }}</td></tr>
            <tr><td>Images</td><td class="num">{{ n(m.index.images) }}</td></tr><tr><td>Nouvelles (24 h)</td><td class="num">{{ n(m.index.indexes_24h) }}</td></tr>
            <tr><td>Mises à jour (24 h)</td><td class="num">{{ n(m.index.mis_a_jour_24h) }}</td></tr><tr><td>Supprimées (24 h)</td><td class="num">{{ n(m.index.supprimes_24h) }}</td></tr>
            <tr><td>Moteur d'index</td><td>{{ m.index.moteur }}</td></tr></tbody></table></div>
          <div class="card pad"><h2>Système</h2><table class="table"><tbody>
            <tr><td>CPU</td><td class="num">{{ m.systeme.cpu_pct ?? '—' }} %</td></tr><tr><td>RAM utilisée</td><td class="num">{{ n(m.systeme.ram_utilisee_mo) }} / {{ n(m.systeme.ram_total_mo) }} Mo</td></tr>
            <tr><td>Mémoire du processus</td><td class="num">{{ m.systeme.processus_rss_mo }} Mo</td></tr><tr><td>Base de données</td><td class="num">{{ m.systeme.base_donnees_mo }} Mo ({{ m.services.base_de_donnees }})</td></tr>
            <tr><td>Disque libre</td><td class="num">{{ m.systeme.disque_libre_go }} Go</td></tr><tr><td>Réseau reçu / émis</td><td class="num">{{ m.systeme.reseau_rx_mo ?? '—' }} / {{ m.systeme.reseau_tx_mo ?? '—' }} Mo</td></tr>
            <tr><td>IA générative locale</td><td>{{ m.services.ia_generative ? 'activée' : 'désactivée (mode extractif)' }}</td></tr></tbody></table></div>
          <div class="card pad"><h2>Codes HTTP (24 h)</h2><table class="table"><tbody><tr v-for="(v, k) in m.robot.http_24h" :key="k"><td>{{ k === '0' ? 'Erreur réseau / bloqué' : k }}</td><td class="num">{{ n(v as number) }}</td></tr></tbody></table></div>
          <div class="card pad"><h2>File d'exploration</h2><table class="table"><tbody><tr v-for="(v, k) in m.robot.frontiere" :key="k"><td>{{ k }}</td><td class="num">{{ n(v as number) }}</td></tr></tbody></table>
            <p class="muted small">Signalements ouverts : {{ m.signalements_ouverts }} · Déréférencements : {{ m.dereferencements_ouverts }}</p></div>
        </div>
      </section>

      <section v-else-if="tab === 'robot'" class="stack">
        <div class="card pad"><h2>Contrôle</h2>
          <div class="row"><button class="btn btn-primary" :disabled="!can('operator')" @click="crawler('start')">Lancer / reprendre</button>
            <button class="btn" :disabled="!can('operator')" @click="crawler('pause')">Suspendre</button>
            <button class="btn btn-danger" :disabled="!can('operator')" @click="crawler('stop')">Arrêter</button></div>
          <p class="muted small">État actuel : {{ m?.robot.etat }}. Le robot s'exécute via <code>python -m coqoriko serve --with-crawler</code> ou <code>python -m coqoriko crawl --forever</code>.</p></div>
        <div class="card pad"><h2>Vitesse d'exploration</h2>
          <div class="row"><label>Délai minimal par site (s) <input v-model.number="cfg.min_delay" class="input sm" type="number" min="0.2" max="60" step="0.1" /></label>
            <label>Requêtes simultanées <input v-model.number="cfg.concurrency" class="input sm" type="number" min="1" max="256" /></label>
            <button class="btn" :disabled="!can('operator')" @click="saveCfg">Enregistrer</button></div></div>
        <div class="card pad"><h2>Ajouter des URL de départ</h2>
          <textarea v-model="seeds" class="input" rows="3" placeholder="https://www.exemple.fr/ (une par ligne)" />
          <button class="btn" :disabled="!can('operator') || !seeds.trim()" @click="addSeeds">Ajouter à la file</button></div>
        <div class="card pad"><h2>Domaines</h2><div class="scroll"><table class="table"><thead><tr><th>Domaine</th><th>Documents</th><th>URL</th><th>robots.txt</th><th>Autorité</th><th>Priorité</th><th></th></tr></thead>
          <tbody><tr v-for="d in domains" :key="d.domain"><td>{{ d.domain }}</td><td class="num">{{ d.documents }}</td><td class="num">{{ d.urls }}</td><td>{{ d.robots_status ?? '—' }}</td>
            <td class="num">{{ (d.host_rank ?? 0).toFixed(2) }}</td><td class="num">{{ d.priority }}</td>
            <td><button class="btn btn-sm" :disabled="!can('operator')" @click="setDomain(d.domain, { excluded: !d.excluded })">{{ d.excluded ? 'Réintégrer' : 'Exclure' }}</button></td></tr></tbody></table></div></div>
      </section>

      <section v-else-if="tab === 'classement'" class="stack">
        <div v-if="weights" class="card pad"><h2>Pondérations de COQORIKO Rank</h2>
          <div class="weights"><label v-for="(desc, k) in weights.description" :key="k" class="w"><span>{{ desc }} <code>{{ k }}</code></span>
            <input v-model.number="draft[k]" class="input sm" type="number" step="0.05" /><small class="muted">défaut {{ weights.defaut[k] }}</small></label></div>
          <div class="row"><button class="btn" @click="evaluate">Évaluer ces pondérations</button>
            <button class="btn btn-primary" :disabled="!can('admin')" @click="saveWeights">Appliquer</button>
            <button class="btn btn-ghost" :disabled="!can('operator')" @click="recompute">Recalculer l'autorité (graphe des liens)</button></div>
          <div v-if="evalRes" class="eval"><table class="table"><thead><tr><th>Jeu</th><th>NDCG@10</th><th>MRR</th><th>P@5</th><th>Rappel@10</th><th>Sans résultat</th><th>P95</th></tr></thead><tbody>
            <tr v-for="(r, lbl) in { 'Actuelles': evalRes.actuels, 'Proposées': evalRes.candidats }" :key="lbl"><td>{{ lbl }}</td><td class="num">{{ r?.['ndcg@10'] }}</td><td class="num">{{ r?.mrr }}</td>
              <td class="num">{{ r?.['p@5'] }}</td><td class="num">{{ r?.['recall@10'] }}</td><td class="num">{{ r?.taux_sans_resultat }}</td><td class="num">{{ r?.latence_p95_ms }} ms</td></tr></tbody></table>
            <p class="muted small">Jeu : {{ evalRes.actuels.jeu }} ({{ evalRes.actuels.requetes }} requêtes).</p></div></div>
        <div class="card pad"><h2>Expliquer un classement</h2>
          <form class="row" @submit.prevent="explain"><input v-model="explainQ" class="input" placeholder="Requête" /><button class="btn">Expliquer</button></form>
          <div v-if="explainRes" class="scroll"><p class="muted small">Intention : {{ explainRes.intent.principale }} · {{ explainRes.total }} résultats · {{ explainRes.took_ms }} ms</p>
            <table class="table"><thead><tr><th>#</th><th>Document</th><th>Score</th><th>Facteurs</th></tr></thead><tbody>
              <tr v-for="(r, i) in explainRes.results" :key="r.id"><td>{{ Number(i) + 1 }}</td><td><a :href="r.url" rel="noopener noreferrer">{{ r.title }}</a><br /><small class="muted">{{ r.url }}</small></td>
                <td class="num">{{ r.score }}</td><td class="feat"><span v-for="(v, k) in r.features" :key="k">{{ k }} {{ v }}</span></td></tr></tbody></table></div></div>
      </section>

      <section v-else-if="tab === 'signalements'" class="stack">
        <div class="card pad"><h2>Signalements ouverts</h2><p v-if="!reports.length" class="muted">Aucun signalement ouvert.</p>
          <table v-else class="table"><tbody><tr v-for="r in reports" :key="r.id"><td>{{ formatDate(r.created_at) }}</td><td>{{ r.reason }}</td><td class="brk">{{ r.url }}<br /><small class="muted">{{ r.comment }}</small></td>
            <td><button class="btn btn-sm" :disabled="!can('operator')" @click="setReport(r.id, 'resolved')">Traité</button> <button class="btn btn-sm btn-ghost" :disabled="!can('operator')" @click="setReport(r.id, 'rejected')">Rejeter</button></td></tr></tbody></table></div>
        <div v-if="can('operator')" class="card pad"><h2>Demandes de déréférencement</h2><p v-if="!removals.length" class="muted">Aucune demande ouverte.</p>
          <table v-else class="table"><tbody><tr v-for="r in removals" :key="r.id"><td>{{ formatDate(r.created_at) }}</td><td>{{ r.legal_basis }}</td><td class="brk">{{ r.url }}<br /><small class="muted">{{ r.details }}</small></td>
            <td><button class="btn btn-sm btn-danger" :disabled="!can('admin')" @click="decide(r.id, 'approve')">Déréférencer</button> <button class="btn btn-sm" :disabled="!can('admin')" @click="decide(r.id, 'reject')">Refuser</button></td></tr></tbody></table></div>
      </section>

      <section v-else-if="tab === 'espaces'" class="stack">
        <div class="card pad"><h2>Moteur pour votre site</h2>
          <p class="muted small">Chaque espace limite la recherche aux domaines d'un client (sous-domaines compris). Il s'intègre
            par un widget ou par une page de résultats hébergée. Seul le nombre de recherches par mois est compté.</p>
          <div class="scroll"><table class="table"><thead><tr><th>Client</th><th>Domaines</th><th>Pages</th><th>Recherches ({{ espaces[0]?.mois || 'mois' }})</th><th>État</th><th></th></tr></thead>
            <tbody><tr v-for="e in espaces" :key="e.id">
              <td><b>{{ e.nom }}</b><br><span class="swatch" :style="{ background: e.couleur }" /> <code class="small">{{ e.cle }}</code></td>
              <td class="brk small">{{ e.domaines.join(', ') }}</td>
              <td class="num">{{ n(e.documents) }}</td>
              <td class="num">{{ n(e.recherches_mois) }}<span v-if="e.quota_mensuel" class="muted"> / {{ n(e.quota_mensuel) }}</span></td>
              <td>{{ e.actif ? 'actif' : 'désactivé' }}</td>
              <td><div class="acts">
                <button class="btn btn-sm" @click="espCode = e">Code</button>
                <template v-if="can('operator')">
                  <button class="btn btn-sm" @click="exploreEsp(e.id)">Explorer</button>
                  <button class="btn btn-sm" @click="putEsp(e.id, { actif: !e.actif }, e.actif ? 'Espace désactivé.' : 'Espace activé.')">{{ e.actif ? 'Désactiver' : 'Activer' }}</button>
                  <button class="btn btn-sm" @click="putEsp(e.id, { nouvelle_cle: true }, 'Nouvelle clé créée : mettez à jour le code du site.')">Nouvelle clé</button>
                  <button v-if="demoCle === e.cle" class="btn btn-sm" title="Retirer de la page commerciale" @click="setDemo(null)">★ Démo</button>
                  <button v-else class="btn btn-sm btn-ghost" title="Montrer cet espace en démonstration sur la page commerciale" @click="setDemo(e.id)">☆ Démo</button>
                </template>
                <button v-if="can('admin')" class="btn btn-sm btn-danger" @click="delEsp(e)">Supprimer</button>
              </div></td></tr>
              <tr v-if="!espaces.length"><td colspan="6" class="muted">Aucun espace pour l'instant.</td></tr></tbody></table></div>
        </div>
        <div v-if="espCode" class="card pad"><h2>Intégration — {{ espCode.nom }}</h2>
          <p class="small">1. Widget, à coller dans une page du site du client (autorisé depuis : {{ espCode.origines.join(', ') || 'aucune origine' }}) :</p>
          <pre class="code">{{ widgetCode(espCode) }}</pre>
          <button class="btn btn-sm" @click="copy(widgetCode(espCode))">Copier le code</button>
          <p class="small">2. Page de résultats hébergée (lien ou formulaire existant du site, paramètre <code>q</code>) :</p>
          <pre class="code">{{ origin }}/site/{{ espCode.cle }}?q=</pre>
          <a class="btn btn-sm" :href="`/site/${espCode.cle}`" target="_blank" rel="noopener">Ouvrir la page</a>
        </div>
        <div v-if="can('operator')" class="card pad"><h2>Demandes de contact <span class="muted small">(page <a href="/pour-votre-site" target="_blank" rel="noopener">pour votre site</a>)</span></h2>
          <div class="row"><select v-model="contactFiltre" class="input sm"><option value="actives">À traiter</option><option value="traitee">Traitées</option>
            <option value="archivee">Archivées</option><option value="toutes">Toutes</option></select></div>
          <div class="scroll"><table class="table"><thead><tr><th>Date</th><th>Contact</th><th>Site · formule</th><th>Message</th><th>Statut</th><th></th></tr></thead><tbody>
            <tr v-for="c in contacts" :key="c.id">
              <td class="num">{{ formatDate(c.created_at) }}</td>
              <td><b>{{ c.organisation }}</b><br>{{ c.nom }}<br><a :href="`mailto:${c.email}`">{{ c.email }}</a><span v-if="c.telephone"><br>{{ c.telephone }}</span></td>
              <td class="brk small">{{ c.site || '—' }}<br>{{ c.formule || '—' }}</td>
              <td class="brk small msg">{{ c.message }}</td>
              <td><select class="input sm" :value="c.statut" @change="setContact(c.id, ($event.target as HTMLSelectElement).value)">
                <option value="nouvelle">nouvelle</option><option value="en-cours">en cours</option><option value="traitee">traitée</option><option value="archivee">archivée</option></select></td>
              <td><button v-if="can('admin')" class="btn btn-sm btn-danger" @click="delContact(c)">Supprimer</button></td></tr>
            <tr v-if="!contacts.length"><td colspan="6" class="muted">Aucune demande.</td></tr></tbody></table></div>
        </div>
        <form v-if="can('operator')" class="card pad stack" @submit.prevent="addEsp"><h2>Nouvel espace client</h2>
          <div class="field"><label for="en">Nom du client</label><input id="en" v-model="newEsp.nom" class="input" maxlength="120" required placeholder="Mairie de …" /></div>
          <div class="field"><label for="ed">Domaines (un par ligne)</label><textarea id="ed" v-model="newEsp.domaines" class="input" rows="2" required placeholder="mairie-exemple.fr" /></div>
          <div class="field"><label for="eo">Sites autorisés à afficher le widget (facultatif, un par ligne)</label>
            <textarea id="eo" v-model="newEsp.origines" class="input" rows="2" placeholder="défaut : https://domaine et https://www.domaine" /></div>
          <div class="row"><label class="small">Couleur <input v-model="newEsp.couleur" type="color" /></label>
            <label class="small">Quota mensuel (0 = aucun) <input v-model.number="newEsp.quota" class="input sm" type="number" min="0" /></label>
            <button class="btn btn-primary">Créer l'espace</button></div>
        </form>
      </section>

      <section v-else-if="tab === 'journaux'" class="stack">
        <div class="card pad"><h2>Journal du robot (200 dernières opérations)</h2><div class="scroll"><table class="table"><thead><tr><th>Heure</th><th>Issue</th><th>HTTP</th><th>ms</th><th>URL</th><th>Détail</th></tr></thead>
          <tbody><tr v-for="l in crawlLog" :key="l.id"><td class="num">{{ new Date(l.ts * 1000).toLocaleTimeString('fr-FR') }}</td><td>{{ l.outcome }}</td><td>{{ l.status }}</td><td class="num">{{ l.ms }}</td><td class="brk">{{ l.url }}</td><td class="brk small">{{ l.error }}</td></tr></tbody></table></div></div>
        <div v-if="can('admin')" class="card pad"><h2>Journal d'audit</h2><div class="scroll"><table class="table"><tbody>
          <tr v-for="a in audit" :key="a.id"><td class="num">{{ new Date(a.ts * 1000).toLocaleString('fr-FR') }}</td><td>{{ a.username }}</td><td>{{ a.action }}</td><td class="brk small">{{ a.detail }}</td></tr></tbody></table></div></div>
      </section>

      <section v-else-if="tab === 'admin'" class="stack">
        <p v-if="!can('admin')" class="muted">Réservé aux administrateurs.</p>
        <template v-else>
          <div class="card pad"><h2>Utilisateurs</h2><table class="table"><thead><tr><th>Identifiant</th><th>Rôle</th><th>MFA</th><th>Dernière connexion</th><th></th></tr></thead><tbody>
            <tr v-for="u in users" :key="u.id"><td>{{ u.username }}</td><td>{{ u.role }}</td><td>{{ u.mfa ? 'oui' : 'non' }}</td><td>{{ formatDate(u.last_login_at) }}</td>
              <td><button v-if="u.username !== me.username" class="btn btn-sm btn-danger" @click="delUser(u.id)">Supprimer</button></td></tr></tbody></table>
            <form class="row" @submit.prevent="addUser"><input v-model="newUser.username" class="input sm" placeholder="identifiant" required />
              <input v-model="newUser.password" class="input sm" type="password" placeholder="mot de passe (12+)" minlength="12" required />
              <select v-model="newUser.role" class="input sm"><option value="viewer">lecture</option><option value="operator">opérateur</option><option value="admin">administrateur</option></select>
              <button class="btn">Créer</button></form>
            <p v-if="created" class="alert">Secret TOTP de {{ created.username }} (affiché une seule fois) : <code>{{ created.totp_secret }}</code></p></div>
          <div class="card pad"><h2>Sauvegardes</h2><button class="btn" @click="backup">Créer une sauvegarde</button>
            <ul><li v-for="b in backups" :key="b.fichier">{{ b.fichier }} — {{ b.taille_mo }} Mo</li></ul>
            <p class="muted small">Restauration : arrêter le service puis remplacer le fichier de base (voir docs/DEPLOYMENT.md).</p></div>
        </template>
      </section>
    </main>
  </div>
</template>

<style scoped>
.console { min-height: 100dvh; background: var(--bg-soft); }
.hdr { display: flex; align-items: center; gap: .8rem; padding: .7rem 1.2rem; background: var(--surface); border-bottom: 1px solid var(--border); flex-wrap: wrap; }
.title { font-weight: 600; color: var(--accent); }
.sp { flex: 1; }
.center { display: grid; place-items: center; min-height: 80vh; padding: 1rem; }
.login { width: min(400px, 100%); padding: 1.8rem; }
.login h1 { font-size: 1.3rem; margin: 0 0 1.2rem; }
.full { width: 100%; }
.body { padding: 1rem 1.2rem 3rem; max-width: 1280px; margin: 0 auto; }
.tabs { display: flex; gap: .3rem; overflow-x: auto; margin-bottom: 1rem; }
.tab { border: 0; background: transparent; padding: .55rem .9rem; border-radius: 10px; font-weight: 600; color: var(--muted); cursor: pointer; white-space: nowrap; }
.msg { max-width: 28rem; white-space: pre-wrap; }
.swatch { display: inline-block; width: .8rem; height: .8rem; border-radius: 3px; vertical-align: middle; }
.acts { display: flex; flex-wrap: wrap; gap: .3rem; }
.code { background: var(--bg-soft); border: 1px solid var(--border); border-radius: 8px; padding: .7rem; overflow-x: auto; font-size: .85rem; white-space: pre; }
.tab.on { background: var(--accent-soft); color: var(--accent); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: .8rem; margin-bottom: 1rem; }
.kpi { padding: 1rem; display: flex; flex-direction: column; gap: .2rem; }
.kpi span { color: var(--muted); font-size: .85rem; }
.kpi b { font-size: 1.7rem; letter-spacing: -.02em; }
.kpi small { color: var(--muted); font-size: .78rem; }
.ok { color: var(--ok); } .warn { color: var(--warn); }
.charts, .grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: .8rem; margin-bottom: 1rem; }
.pad { padding: 1rem 1.2rem; }
.pad h2 { font-size: 1rem; margin: 0 0 .7rem; }
.stack { display: grid; gap: 1rem; }
.row { display: flex; gap: .6rem; flex-wrap: wrap; align-items: center; margin: .5rem 0; }
.row label { display: flex; gap: .5rem; align-items: center; }
.input.sm { width: auto; min-width: 90px; min-height: 38px; padding: .4rem .6rem; }
.scroll { overflow: auto; max-height: 520px; }
.brk { word-break: break-all; }
.small { font-size: .8rem; }
.weights { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: .6rem 1rem; margin-bottom: .8rem; }
.w { display: grid; grid-template-columns: 1fr 90px; gap: .2rem .5rem; align-items: center; font-size: .88rem; }
.w small { grid-column: 1 / -1; }
.feat { display: flex; flex-wrap: wrap; gap: .2rem .6rem; font-size: .75rem; color: var(--muted); font-variant-numeric: tabular-nums; }
@media (max-width: 500px) { .charts, .grid2 { grid-template-columns: 1fr; } }
</style>
