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
import WikiPanel from '@/components/WikiPanel.vue'
import { EMPTY, wikiLookup, type WikiLookup } from '@/lib/wiki'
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
const wiki = ref<WikiLookup>(EMPTY)
const wikiImgFail = ref<Set<string>>(new Set())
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
  // Wikipédia en parallèle (page 1 de « Tous » seulement) : n'attend pas et ne ralentit pas l'index COQORIKO
  wiki.value = EMPTY
  const wikiReq = vertical.value === 'web' && page.value === 1 ? wikiLookup(query) : Promise.resolve(EMPTY)
  wikiReq.then((w) => { if (q.value === query) wiki.value = w })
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
// Articles Wikipédia absents des résultats de l'index (pas de doublon), insérés en bloc après les 3 premiers
const wikiItems = computed(() => {
  const seen = new Set(web.value.map((r) => decodeURI(r.url)))
  return wiki.value.results.filter((w) => !seen.has(decodeURI(w.url))).slice(0, web.value.length ? 4 : 8)
})
const fold = (x: string) => x.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
// Wikipédia a l'article exact (fiche affichée) et aucun des premiers résultats de l'index ne porte ce nom :
// le bloc Wikipédia passe en tête (cas d'un sujet encore absent de l'index local).
const localStrong = computed(() => {
  const fq = fold(q.value)
  return web.value.slice(0, 3).some((r) => fold(r.title).includes(fq))
})
const wikiAt = computed(() => (wiki.value.panel && !localStrong.value ? 0 : Math.min(3, web.value.length)))
function rankOf(idx: number) { return (data.value ? (data.value.page - 1) * data.value.per_page : 0) + idx + 1 + (idx >= wikiAt.value ? wikiItems.value.length : 0) }
const related = computed(() => {
  if (data.value?.related.length) return data.value.related
  const panel = wiki.value.panel?.title
  return wiki.value.results.map((w) => w.title).filter((t) => t !== panel && t.toLowerCase() !== q.value.toLowerCase()).slice(0, 6)
})
// Numéros de page compacts : 1 … 4 5 [6] 7 8 … 20
const pageItems = computed<(number | '…')[]>(() => {
  const n = pages.value, cur = page.value, out: (number | '…')[] = []
  const lo = Math.max(2, cur - 2), hi = Math.min(n - 1, cur + 2)
  out.push(1)
  if (lo > 2) out.push(lo === 3 ? 2 : '…')
  for (let p = lo; p <= hi; p++) out.push(p)
  if (hi < n - 1) out.push(hi === n - 2 ? n - 1 : '…')
  if (n > 1) out.push(n)
  return out
})
function pathOf(url: string) { return displayUrl(url).slice(1).map((p) => p.replace(/[_+]/g, ' ')).join(' › ') }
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
          <button v-if="tb.ready" class="tab" :class="{ on: vertical === tb.type }" :title="tb.beta ? `${tb.label()} (${t.beta})` : undefined" :aria-current="vertical === tb.type ? 'page' : undefined"
                  @click="nav({ type: tb.type === 'web' ? undefined : tb.type!, page: undefined })">
            {{ tb.label() }}<span v-if="tb.beta" class="sr-only"> ({{ t.beta }})</span>
          </button>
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

        <div class="cols">
        <div class="colmain">
        <p v-if="!data.results.length && wikiItems.length" class="muted gap">L'index COQORIKO n'a pas encore de page pour cette recherche : voici les articles de Wikipédia.</p>
        <div v-else-if="!data.results.length" class="empty">
          <div class="empty-ic" aria-hidden="true"><Icon name="search" :size="28" /></div>
          <p class="empty-t"><b>{{ t.noResults }}</b></p>
          <ul class="muted">
            <li>Vérifiez l'orthographe ou essayez des mots plus généraux.</li>
            <li>L'index COQORIKO est en construction : il ne couvre pas encore tout le web.</li>
            <li><RouterLink to="/webmaster">Proposez une page</RouterLink> à notre robot d'exploration.</li>
          </ul>
        </div>

        <TrialBar v-if="trial && vertical === 'web'" :query="q" :avis="avis" @changed="loadAvis" />

        <WikiPanel v-if="wiki.panel" class="kp-top" :panel="wiki.panel" :licence="wiki.licence" />
        <template v-for="part in [0, 1]" :key="part">
        <section v-if="part === 1 && wikiItems.length" class="wblock" aria-labelledby="wb-t">
          <h2 id="wb-t" class="wb-h"><span class="wlogo" aria-hidden="true">W</span> Wikipédia</h2>
          <ol class="results">
            <li v-for="(w, i) in wikiItems" :key="w.url" class="res wres">
              <div class="wtxt">
                <h3 class="ttl"><a :href="w.url" :target="prefs.newTab ? '_blank' : undefined" rel="noopener noreferrer">{{ w.title }}</a></h3>
                <p v-if="w.description" class="wdesc">{{ w.description }}</p>
                <p class="snip"><template v-for="(sg, j) in w.snippet_segments" :key="j"><b v-if="sg.h">{{ sg.t }}</b><template v-else>{{ sg.t }}</template></template></p>
                <TrialRate v-if="trial" :query="q" :url="w.url" :rank="wikiAt + i + 1" :current="avisByUrl.get(w.url)" />
              </div>
              <img v-if="w.thumbnail && !wikiImgFail.has(w.url)" class="wthumb" :src="w.thumbnail" alt="" loading="lazy" @error="wikiImgFail.add(w.url)" />
            </li>
          </ol>
          <p class="wsrc muted">Contenus de Wikipédia (licence <a :href="wiki.licence?.url" rel="noopener noreferrer license">{{ wiki.licence?.nom || 'CC BY-SA' }}</a>), interrogés en direct sans transmettre votre adresse IP.</p>
        </section>
        <ol v-if="web.length && (part === 0 ? wikiAt > 0 : web.length > wikiAt)" class="results" :start="rankOf(part === 0 ? 0 : wikiAt)">
          <template v-for="(r, idx) in web" :key="r.id">
          <li v-if="part === 0 ? idx < wikiAt : idx >= wikiAt" class="res">
            <div class="src">
              <img v-if="!failedIcons.has(r.domain)" class="fav" :src="`/api/favicon/${encodeURIComponent(r.domain)}`" alt="" width="26" height="26" loading="lazy"
                   @error="failedIcons.add(r.domain)" @load="($event.target as HTMLImageElement).naturalWidth === 0 && failedIcons.add(r.domain)" />
              <span v-else class="mono" :style="{ background: `hsl(${hue(r.domain)} 55% 45%)` }" aria-hidden="true">{{ initial(r.domain) }}</span>
              <div class="srctxt"><span class="dom">{{ r.domain.replace(/^www\./, '') }}</span>
                <span v-if="pathOf(r.url)" class="crumbs">{{ pathOf(r.url) }}</span></div>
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
            <TrialRate v-if="trial" :query="q" :url="r.url" :rank="rankOf(idx)" :current="avisByUrl.get(r.url)" />
          </li>
          </template>
        </ol>
        </template>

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
          <button class="pn" :class="{ ghost: page <= 1 }" :disabled="page <= 1" :aria-hidden="page <= 1 || undefined"
                  @click="nav({ page: String(page - 1) })"><Icon name="chev-left" :size="18" /><span>{{ t.prev }}</span></button>
          <ol class="pgs">
            <li v-for="(p, i) in pageItems" :key="`${p}-${i}`">
              <span v-if="p === '…'" class="gap-dots" aria-hidden="true">…</span>
              <button v-else class="pg" :class="{ on: p === page }" :aria-label="`Page ${p}`"
                      :aria-current="p === page ? 'page' : undefined" @click="nav({ page: String(p) })">{{ p }}</button>
            </li>
          </ol>
          <span class="pgm" aria-hidden="true">{{ t.pageOf(page, pages) }}</span>
          <button class="pn" :class="{ ghost: page >= pages }" :disabled="page >= pages" :aria-hidden="page >= pages || undefined"
                  @click="nav({ page: String(page + 1) })"><span>{{ t.next }}</span><Icon name="chev-right" :size="18" /></button>
        </nav>

        <section v-if="related.length && vertical === 'web'" class="related" aria-labelledby="rel-t">
          <h2 id="rel-t">{{ t.related }}</h2>
          <div class="chips"><RouterLink v-for="r in related" :key="r" class="chip" :to="{ path: '/recherche', query: { q: r } }">
            <Icon name="search" :size="16" /> {{ r }}</RouterLink></div>
        </section>
        <p class="priv muted"><Icon name="shield" :size="16" /> Recherche non associée à votre identité : ni compte, ni pistage, ni profil publicitaire.
          <RouterLink to="/confidentialite">En savoir plus</RouterLink></p>
        </div>
        <div class="colside"><WikiPanel v-if="wiki.panel" :panel="wiki.panel" :licence="wiki.licence" /></div>
        </div>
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
.sbw { flex: 1; max-width: 690px; min-width: 0; }
.tools { display: flex; align-items: center; gap: .2rem; margin-left: auto; }
.ai { background: var(--accent-soft); color: var(--accent); }
.ib { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; border: 0; border-radius: 50%; background: transparent; color: var(--accent); cursor: pointer; }
.ib:hover { background: var(--surface-2); }
.tabs { display: flex; gap: .2rem; overflow-x: auto; padding: 0 clamp(.75rem, 3vw, 1.5rem); padding-left: calc(clamp(.75rem, 3vw, 1.5rem) + 160px); scrollbar-width: none; }
.tab { border: 0; background: transparent; padding: .65rem .85rem; color: var(--muted); font-weight: 600; font-size: .92rem; cursor: pointer; border-bottom: 3px solid transparent; border-radius: 6px 6px 0 0; white-space: nowrap; transition: color .15s, border-color .15s, background .15s; }
.tab:hover { background: var(--surface-2); }
.tab:hover { color: var(--fg); }
.tab.on { color: var(--accent); border-bottom-color: var(--accent); }
.main { flex: 1; width: 100%; max-width: 1180px; padding: 1rem clamp(.75rem, 3vw, 1.5rem) 3rem; margin-left: calc(clamp(.75rem, 3vw, 1.5rem) + 160px); }
.filters { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin-bottom: .8rem; }
.sel { border: 1px solid var(--border); background: var(--surface); border-radius: 999px; padding: .35rem .8rem; font-size: .85rem; color: var(--fg-2); min-height: 36px; cursor: pointer; transition: border-color .15s, background .15s; }
.sel:hover { border-color: color-mix(in srgb, var(--accent) 40%, var(--border)); }
.meta { margin: 0 0 0 .4rem; color: var(--muted); font-size: .85rem; font-variant-numeric: tabular-nums; }
.spell { font-size: 1.05rem; margin: .2rem 0 1rem; }
.results { list-style: none; margin: 0; padding: 0; }
.cols { display: grid; grid-template-columns: minmax(0, 680px) minmax(0, 380px); gap: 3.5rem; align-items: start; }
.colside { position: sticky; top: 130px; }
.kp-top { display: none; margin-bottom: 1rem; }
.gap { margin: .2rem 0 .6rem; }
.wblock { margin: .4rem 0 .6rem; padding: .9rem 1.1rem .4rem; border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface); }
.wb-h { display: flex; align-items: center; gap: .55rem; margin: 0 0 .2rem; font-size: 1rem; }
.wlogo { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; background: var(--surface-2); border: 1px solid var(--border); font-family: Georgia, 'Times New Roman', serif; font-weight: 700; font-size: .95rem; }
.wres { display: flex; gap: 1rem; align-items: flex-start; padding: .75rem 0; border-top: 1px solid var(--border); }
.wres:first-child { border-top: 0; }
.wtxt { flex: 1; min-width: 0; }
.wres .ttl { font-size: 1.1rem; }
.wdesc { margin: .1rem 0 0; font-size: .85rem; color: var(--muted); }
.wthumb { width: 92px; height: 92px; object-fit: cover; border-radius: 10px; flex-shrink: 0; background: var(--surface-2); }
.wsrc { font-size: .75rem; margin: .4rem 0 .5rem; }
.res { padding: 1rem 0 1.2rem; position: relative; }
@media (hover: hover) { .res:hover :deep(.rate) { opacity: 1; } }
.src { display: flex; align-items: center; gap: .7rem; margin-bottom: .35rem; }
.fav, .mono { width: 28px; height: 28px; border-radius: 50%; flex-shrink: 0; background: var(--surface-2); border: 1px solid var(--border); padding: 4px; object-fit: contain; }
.mono { display: grid; place-items: center; color: #fff; font-weight: 700; font-size: .8rem; border: 0; padding: 0; }
.srctxt { display: flex; flex-direction: column; line-height: 1.25; min-width: 0; }
.dom { font-size: .9rem; color: var(--fg); }
.crumbs { font-size: .8rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: min(60vw, 520px); }
.dom { font-weight: 500; }
.more { margin-left: auto; border: 0; background: transparent; color: var(--muted); width: 34px; height: 34px; border-radius: 50%; cursor: pointer; }
.more:hover { background: var(--surface-2); color: var(--fg); }
.ttl { margin: 0; font-size: 1.22rem; font-weight: 600; line-height: 1.3; letter-spacing: -.005em; }
.ttl a { color: var(--link); }
.ttl a:visited { color: var(--link-visited); }
.ttl mark { background: transparent; color: inherit; }
.snip { margin: .3rem 0 0; color: var(--fg-2); font-size: .97rem; }
.snip b { color: var(--fg); font-weight: 600; }
.date { color: var(--muted); }
.empty { padding: 1.5rem 1.5rem 1.2rem; margin: .5rem 0 1.5rem; border: 1px solid var(--border); border-radius: 16px; background: var(--surface); }
.empty-ic { display: grid; place-items: center; width: 52px; height: 52px; border-radius: 50%; background: var(--accent-soft); color: var(--accent); margin-bottom: .6rem; }
.empty-t { font-size: 1.1rem; margin: 0 0 .4rem; }
.empty ul { padding-left: 1.2rem; margin: 0; line-height: 1.8; }
.pager { display: flex; align-items: center; justify-content: center; gap: .5rem; margin: 2.2rem 0 1rem; padding-top: 1.4rem; border-top: 1px solid var(--border); }
.pgs { display: flex; align-items: center; gap: .25rem; list-style: none; margin: 0; padding: 0; }
.pg { min-width: 40px; height: 40px; padding: 0 .55rem; border-radius: 12px; border: 1px solid transparent; background: transparent; cursor: pointer; color: var(--fg-2); font-weight: 600; font-size: .95rem; font-variant-numeric: tabular-nums; transition: background .15s, color .15s, border-color .15s; }
.pg:hover:not(.on) { background: var(--surface-2); color: var(--accent); }
.pg.on { background: var(--accent); color: var(--accent-fg); box-shadow: 0 4px 12px color-mix(in srgb, var(--accent) 30%, transparent); cursor: default; }
.pg:focus-visible, .pn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.gap-dots { display: inline-grid; place-items: center; width: 28px; height: 40px; color: var(--muted); letter-spacing: .05em; user-select: none; }
.pn { display: inline-flex; align-items: center; gap: .3rem; height: 40px; padding: 0 .95rem; border-radius: 999px; border: 1px solid var(--border); background: var(--surface); color: var(--accent); font-weight: 600; font-size: .9rem; cursor: pointer; transition: background .15s, border-color .15s; }
.pn:hover:not(:disabled) { background: var(--accent-soft); border-color: color-mix(in srgb, var(--accent) 35%, var(--border)); }
.pn.ghost { visibility: hidden; }
.pgm { display: none; color: var(--fg-2); font-size: .9rem; font-weight: 600; font-variant-numeric: tabular-nums; }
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
@media (max-width: 1180px) {
  .cols { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .colside { display: none; }
  .kp-top { display: block; }
}
@media (max-width: 900px) {
  .tabs { padding-left: clamp(.75rem, 3vw, 1.5rem); }
  .main { margin-left: 0; margin-inline: auto; }
}
@media (max-width: 640px) {
  .bar { flex-wrap: wrap; }
  .sbw { order: 3; flex-basis: 100%; max-width: none; }
  .ttl { font-size: 1.1rem; }
  .meta { margin-left: 0; width: 100%; }
  .pgs { display: none; }
  .pgm { display: inline; flex: 1; text-align: center; }
  .pager { justify-content: space-between; }
  .pn.ghost { visibility: hidden; }
}
</style>
