<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Logo from '@/components/Logo.vue'
import SearchBox from '@/components/SearchBox.vue'
import AppsMenu from '@/components/AppsMenu.vue'
import Icon from '@/components/Icon.vue'
import ReportDialog from '@/components/ReportDialog.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import TrialBar from '@/components/TrialBar.vue'
import TrialRate from '@/components/TrialRate.vue'
import { fetchAvis, loadTrial, trial, type Avis } from '@/lib/trial'
import { api, ApiError, displayUrl, formatDate, type ImageResult, type SearchResponse, type VideoResult, type WebResult } from '@/lib/api'
import { prefs, toggleTheme } from '@/lib/prefs'
import { t } from '@/lib/i18n'

const route = useRoute()
const router = useRouter()
const q = ref('')
const data = ref<SearchResponse<any> | null>(null)
const loading = ref(false)
const error = ref('')
const reportUrl = ref<string | null>(null)
const failedIcons = ref<Set<string>>(new Set())
const avis = ref<Avis[]>([])
const avisByUrl = computed(() => new Map(avis.value.filter((a) => a.kind === 'result').map((a) => [a.url, a])))
async function loadAvis() {
  avis.value = trial.value && q.value ? await fetchAvis(q.value).catch(() => []) : []
}

type Tab = { key: string; label: () => string; type: string | null; ready: boolean; beta?: boolean }
const tabs: Tab[] = [
  { key: 'web', label: () => t.value.all, type: 'web', ready: true },
  { key: 'images', label: () => t.value.images, type: 'images', ready: true, beta: true },
  { key: 'videos', label: () => t.value.videos, type: 'videos', ready: true, beta: true },
  { key: 'news', label: () => t.value.news, type: 'news', ready: true, beta: true },
  { key: 'maps', label: () => t.value.maps, type: null, ready: false },
  { key: 'shopping', label: () => t.value.shopping, type: null, ready: false },
  { key: 'documents', label: () => t.value.documents, type: null, ready: false },
]
const vertical = computed(() => (['web', 'images', 'videos', 'news'].includes(String(route.query.type)) ? String(route.query.type) : 'web'))
const page = computed(() => Math.max(1, parseInt(String(route.query.page || '1'), 10) || 1))
const lang = computed(() => String(route.query.lang || prefs.resultLang || ''))
const period = computed(() => String(route.query.periode || ''))
const sort = computed(() => String(route.query.tri || 'relevance'))
const pages = computed(() => (data.value ? Math.min(50, Math.ceil(data.value.total / data.value.per_page)) : 0))

async function load() {
  const query = String(route.query.q || '').trim()
  q.value = query
  document.title = query ? `${query} — COQORIKO` : 'COQORIKO'
  if (!query) { data.value = null; return }
  loading.value = true
  error.value = ''
  try {
    data.value = await api<SearchResponse<any>>('/api/search', { params: {
      q: query, page: page.value, per_page: vertical.value === 'images' ? 20 : prefs.perPage, vertical: vertical.value,
      lang: lang.value || undefined, time: period.value || undefined, sort: vertical.value === 'news' ? sort.value : undefined,
    } })
  } catch (e) {
    data.value = null
    error.value = e instanceof ApiError && e.status === 429 ? 'Trop de requêtes : patientez quelques secondes.' : 'Le service de recherche est momentanément indisponible.'
  } finally {
    loading.value = false
    window.scrollTo({ top: 0 })
  }
  await loadTrial()
  await loadAvis()
}
watch(() => route.fullPath, load, { immediate: true })

function nav(patch: Record<string, string | undefined>) {
  const query: Record<string, string> = {}
  for (const [k, v] of Object.entries({ ...route.query, ...patch })) if (v) query[k] = String(v)
  router.push({ path: '/recherche', query })
}
function submit(query: string) { nav({ q: query, page: undefined }) }
const web = computed(() => (vertical.value === 'web' || vertical.value === 'news') ? (data.value?.results as WebResult[] | undefined) || [] : [])
const imgs = computed(() => vertical.value === 'images' ? (data.value?.results as ImageResult[] | undefined) || [] : [])
const vids = computed(() => vertical.value === 'videos' ? (data.value?.results as VideoResult[] | undefined) || [] : [])
function initial(d: string) { return d.replace(/^www\./, '').charAt(0).toUpperCase() }
function hue(d: string) { let h = 0; for (const c of d) h = (h * 31 + c.charCodeAt(0)) % 360; return h }
</script>

<template>
  <div class="page">
    <a href="#res" class="skip-link">Aller aux résultats</a>
    <header class="hdr">
      <div class="bar">
        <RouterLink to="/" class="brand" aria-label="Accueil COQORIKO"><Logo variant="compact" :height="34" /></RouterLink>
        <div class="sbw"><SearchBox v-model="q" @submit="submit" /></div>
        <div class="tools">
          <RouterLink :to="{ path: '/ai', query: { q } }" class="btn btn-sm ai"><Icon name="sparkle" :size="18" /> AI</RouterLink>
          <button class="ib" :aria-label="t.theme" @click="toggleTheme"><Icon :name="prefs.theme === 'dark' ? 'sun' : 'moon'" /></button>
          <AppsMenu />
        </div>
      </div>
      <nav class="tabs" aria-label="Catégories">
        <template v-for="tb in tabs" :key="tb.key">
          <button v-if="tb.ready" class="tab" :class="{ on: vertical === tb.type }" :aria-current="vertical === tb.type ? 'page' : undefined"
                  @click="nav({ type: tb.type === 'web' ? undefined : tb.type!, page: undefined })">
            {{ tb.label() }}<span v-if="tb.beta" class="sup">{{ t.beta }}</span>
          </button>
          <span v-else class="tab off" aria-disabled="true" :title="t.soon">{{ tb.label() }}<span class="sup">{{ t.soon }}</span></span>
        </template>
      </nav>
    </header>

    <main id="res" class="main">
      <div class="filters">
        <label class="sr-only" for="f-lang">Langue</label>
        <select id="f-lang" class="sel" :value="lang" @change="nav({ lang: ($event.target as HTMLSelectElement).value || undefined, page: undefined })">
          <option value="">{{ t.anyLang }}</option><option value="fr">Français</option><option value="en">English</option>
          <option value="de">Deutsch</option><option value="es">Español</option><option value="it">Italiano</option>
        </select>
        <label class="sr-only" for="f-time">Période</label>
        <select id="f-time" class="sel" :value="period" @change="nav({ periode: ($event.target as HTMLSelectElement).value || undefined, page: undefined })">
          <option value="">{{ t.anyTime }}</option><option value="day">{{ t.day }}</option><option value="week">{{ t.week }}</option>
          <option value="month">{{ t.month }}</option><option value="year">{{ t.year }}</option>
        </select>
        <select v-if="vertical === 'news'" class="sel" aria-label="Tri" :value="sort" @change="nav({ tri: ($event.target as HTMLSelectElement).value })">
          <option value="relevance">Pertinence</option><option value="date">Plus récents</option>
        </select>
        <p v-if="data && !loading" class="meta" role="status">{{ t.results(data.total, data.total_is_estimate, data.took_ms) }}</p>
      </div>

      <div v-if="loading" class="skeleton" aria-busy="true" aria-label="Chargement">
        <div v-for="i in 4" :key="i" class="sk"><span /><span /><span /></div>
      </div>
      <p v-else-if="error" class="alert alert-error" role="alert">{{ error }}</p>

      <template v-else-if="data">
        <p v-if="data.corrected_query" class="spell">{{ t.showingFor }} <RouterLink :to="{ path: '/recherche', query: { ...route.query, q: data.corrected_query } }"><b>{{ data.corrected_query }}</b></RouterLink></p>
        <p v-else-if="data.suggested_query" class="spell">{{ t.didYouMean }} <RouterLink :to="{ path: '/recherche', query: { ...route.query, q: data.suggested_query } }"><b>{{ data.suggested_query }}</b></RouterLink></p>

        <div v-if="!data.results.length" class="empty">
          <p><b>{{ t.noResults }}</b></p>
          <ul class="muted">
            <li>Vérifiez l'orthographe ou essayez des mots plus généraux.</li>
            <li>L'index COQORIKO est en construction : il ne couvre pas encore tout le web.</li>
            <li><RouterLink to="/webmaster">Proposez une page</RouterLink> à notre robot d'exploration.</li>
          </ul>
        </div>

        <TrialBar v-if="trial && vertical === 'web'" :query="q" :avis="avis" @changed="loadAvis" />

        <ol v-if="web.length" class="results" :start="(data.page - 1) * data.per_page + 1">
          <li v-for="(r, idx) in web" :key="r.id" class="res">
            <div class="src">
              <img v-if="!failedIcons.has(r.domain)" class="fav" :src="`/api/favicon/${encodeURIComponent(r.domain)}`" alt="" width="26" height="26" loading="lazy"
                   @error="failedIcons.add(r.domain)" @load="($event.target as HTMLImageElement).naturalWidth === 0 && failedIcons.add(r.domain)" />
              <span v-else class="mono" :style="{ background: `hsl(${hue(r.domain)} 55% 45%)` }" aria-hidden="true">{{ initial(r.domain) }}</span>
              <div class="srctxt"><span class="dom">{{ r.domain.replace(/^www\./, '') }}</span>
                <span class="crumbs">{{ displayUrl(r.url).join(' › ') }}</span></div>
              <button class="more" :aria-label="`${t.report} : ${r.title}`" :title="t.report" @click="reportUrl = r.url"><Icon name="dots" :size="18" /></button>
            </div>
            <h3 class="ttl"><a :href="r.url" :target="prefs.newTab ? '_blank' : undefined" rel="noopener noreferrer">
              <template v-for="(s, i) in r.title_segments" :key="i"><mark v-if="s.h">{{ s.t }}</mark><template v-else>{{ s.t }}</template></template>
            </a></h3>
            <p class="snip">
              <span v-if="r.date" class="date">{{ formatDate(r.date) }} — </span>
              <template v-for="(s, i) in r.snippet_segments" :key="i"><b v-if="s.h">{{ s.t }}</b><template v-else>{{ s.t }}</template></template>
              <span v-if="!r.snippet_segments.length" class="muted">Aucun extrait disponible (directive du site).</span>
            </p>
            <TrialRate v-if="trial" :query="q" :url="r.url" :rank="(data.page - 1) * data.per_page + idx + 1" :current="avisByUrl.get(r.url)" />
          </li>
        </ol>

        <div v-if="imgs.length" class="imgs">
          <p class="note muted">Les vignettes sont chargées directement depuis les sites d'origine (sans transmettre votre recherche).
            <RouterLink to="/parametres">Désactiver</RouterLink></p>
          <div class="igrid">
            <a v-for="im in imgs" :key="im.image_url" :href="im.page_url" class="ic card" rel="noopener noreferrer">
              <img v-if="prefs.showImages" :src="im.image_url" :alt="im.alt || im.page_title" loading="lazy" referrerpolicy="no-referrer" />
              <span v-else class="noimg">{{ im.alt || 'Image' }}</span>
              <span class="cap"><b>{{ im.alt || im.page_title }}</b><span>{{ im.domain }}</span></span>
            </a>
          </div>
        </div>

        <ol v-if="vids.length" class="results">
          <li v-for="v in vids" :key="v.video_url" class="res">
            <div class="src"><span class="mono" :style="{ background: `hsl(${hue(v.domain)} 55% 45%)` }" aria-hidden="true"><Icon name="video" :size="16" /></span>
              <div class="srctxt"><span class="dom">{{ v.domain }}</span><span class="crumbs">{{ v.duration ? `Durée ${v.duration.replace('PT', '').toLowerCase()}` : 'Vidéo' }}</span></div></div>
            <h3 class="ttl"><a :href="v.page_url" rel="noopener noreferrer">{{ v.title }}</a></h3>
            <p class="snip">Sur la page : {{ v.page_title }} — <a :href="v.video_url" rel="noopener noreferrer">source de la vidéo</a></p>
          </li>
        </ol>

        <nav v-if="pages > 1 && vertical !== 'images'" class="pager" aria-label="Pagination">
          <button class="btn btn-sm" :disabled="page <= 1" @click="nav({ page: String(page - 1) })">{{ t.prev }}</button>
          <template v-for="p in pages" :key="p">
            <button v-if="Math.abs(p - page) < 4 || p === 1 || p === pages" class="pg" :class="{ on: p === page }"
                    :aria-current="p === page ? 'page' : undefined" @click="nav({ page: String(p) })">{{ p }}</button>
          </template>
          <button class="btn btn-sm" :disabled="page >= pages" @click="nav({ page: String(page + 1) })">{{ t.next }}</button>
        </nav>

        <section v-if="data.related.length" class="related" aria-labelledby="rel-t">
          <h2 id="rel-t">{{ t.related }}</h2>
          <div class="chips"><RouterLink v-for="r in data.related" :key="r" class="chip" :to="{ path: '/recherche', query: { q: r } }">
            <Icon name="search" :size="16" /> {{ r }}</RouterLink></div>
        </section>
        <p class="priv muted"><Icon name="shield" :size="16" /> Recherche non associée à votre identité : ni compte, ni pistage, ni profil publicitaire.
          <RouterLink to="/confidentialite">En savoir plus</RouterLink></p>
      </template>
    </main>
    <ReportDialog :url="reportUrl" @close="reportUrl = null" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.page { min-height: 100dvh; display: flex; flex-direction: column; }
.hdr { position: sticky; top: 0; z-index: 20; background: color-mix(in srgb, var(--bg) 92%, transparent); backdrop-filter: blur(10px); border-bottom: 1px solid var(--border); }
.bar { display: flex; align-items: center; gap: clamp(.6rem, 2vw, 1.6rem); padding: .8rem clamp(.75rem, 3vw, 1.5rem) .4rem; }
.brand { flex-shrink: 0; }
.sbw { flex: 1; max-width: 690px; }
.tools { display: flex; align-items: center; gap: .2rem; margin-left: auto; }
.ai { background: var(--accent-soft); color: var(--accent); }
.ib { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; border: 0; border-radius: 50%; background: transparent; color: var(--accent); cursor: pointer; }
.ib:hover { background: var(--surface-2); }
.tabs { display: flex; gap: .2rem; overflow-x: auto; padding: 0 clamp(.75rem, 3vw, 1.5rem); padding-left: calc(clamp(.75rem, 3vw, 1.5rem) + 160px); scrollbar-width: none; }
.tab { border: 0; background: transparent; padding: .65rem .8rem; color: var(--muted); font-weight: 600; font-size: .92rem; cursor: pointer; border-bottom: 3px solid transparent; white-space: nowrap; }
.tab:hover { color: var(--fg); }
.tab.on { color: var(--accent); border-bottom-color: var(--accent); }
.tab.off { opacity: .5; cursor: default; }
.sup { font-size: .6rem; margin-left: .3rem; vertical-align: super; text-transform: uppercase; letter-spacing: .03em; }
.main { flex: 1; width: 100%; max-width: 860px; padding: 1rem clamp(.75rem, 3vw, 1.5rem) 3rem; margin-left: calc(clamp(.75rem, 3vw, 1.5rem) + 160px); }
.filters { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin-bottom: .8rem; }
.sel { border: 1px solid var(--border); background: var(--surface); border-radius: 999px; padding: .35rem .8rem; font-size: .85rem; color: var(--fg-2); min-height: 36px; }
.meta { margin: 0 0 0 auto; color: var(--muted); font-size: .85rem; }
.spell { font-size: 1.05rem; margin: .2rem 0 1rem; }
.results { list-style: none; margin: 0; padding: 0; }
.res { padding: 1rem 0 1.15rem; }
.src { display: flex; align-items: center; gap: .7rem; margin-bottom: .35rem; }
.fav, .mono { width: 28px; height: 28px; border-radius: 50%; flex-shrink: 0; background: var(--surface-2); border: 1px solid var(--border); padding: 4px; object-fit: contain; }
.mono { display: grid; place-items: center; color: #fff; font-weight: 700; font-size: .8rem; border: 0; padding: 0; }
.srctxt { display: flex; flex-direction: column; line-height: 1.25; min-width: 0; }
.dom { font-size: .9rem; color: var(--fg); }
.crumbs { font-size: .8rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 60vw; }
.more { margin-left: auto; border: 0; background: transparent; color: var(--muted); width: 34px; height: 34px; border-radius: 50%; cursor: pointer; }
.more:hover { background: var(--surface-2); color: var(--fg); }
.ttl { margin: 0; font-size: 1.22rem; font-weight: 600; line-height: 1.3; letter-spacing: -.005em; }
.ttl a { color: var(--link); }
.ttl a:visited { color: var(--link-visited); }
.ttl mark { background: transparent; color: inherit; }
.snip { margin: .3rem 0 0; color: var(--fg-2); font-size: .97rem; }
.snip b { color: var(--fg); font-weight: 600; }
.date { color: var(--muted); }
.empty { padding: 1rem 0 2rem; }
.empty ul { padding-left: 1.2rem; }
.pager { display: flex; align-items: center; gap: .3rem; flex-wrap: wrap; margin: 1.5rem 0; }
.pg { width: 40px; height: 40px; border-radius: 50%; border: 0; background: transparent; cursor: pointer; color: var(--link); font-weight: 600; }
.pg.on { background: var(--accent); color: var(--accent-fg); }
.pg:hover:not(.on) { background: var(--surface-2); }
.related h2 { font-size: 1.1rem; margin: 2rem 0 .8rem; }
.chips { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: .5rem; }
.chip { display: flex; gap: .6rem; align-items: center; background: var(--surface-2); border-radius: 999px; padding: .6rem 1rem; color: var(--fg); font-weight: 600; font-size: .93rem; }
.chip:hover { text-decoration: none; filter: brightness(.97); }
.priv { display: flex; gap: .4rem; align-items: center; font-size: .82rem; margin-top: 2rem; flex-wrap: wrap; }
.imgs .note { font-size: .82rem; }
.igrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: .8rem; }
.igrid .ic { overflow: hidden; display: flex; flex-direction: column; color: var(--fg); }
.igrid img { width: 100%; height: 150px; object-fit: cover; background: var(--surface-2); }
.noimg { height: 150px; display: grid; place-items: center; background: var(--surface-2); padding: .5rem; font-size: .8rem; color: var(--muted); text-align: center; }
.cap { display: flex; flex-direction: column; padding: .5rem .7rem; font-size: .8rem; }
.cap b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cap span { color: var(--muted); }
.skeleton .sk { padding: 1rem 0; display: grid; gap: .5rem; }
.sk span { display: block; height: 14px; border-radius: 6px; background: var(--surface-2); animation: pulse 1.2s infinite ease-in-out; }
.sk span:nth-child(1) { width: 30%; } .sk span:nth-child(2) { width: 65%; height: 20px; } .sk span:nth-child(3) { width: 90%; }
@keyframes pulse { 50% { opacity: .5; } }
@media (max-width: 900px) {
  .tabs { padding-left: clamp(.75rem, 3vw, 1.5rem); }
  .main { margin-left: 0; margin-inline: auto; }
}
@media (max-width: 640px) {
  .bar { flex-wrap: wrap; }
  .sbw { order: 3; flex-basis: 100%; max-width: none; }
  .ttl { font-size: 1.1rem; }
  .meta { margin-left: 0; width: 100%; }
}
</style>
