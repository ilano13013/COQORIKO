<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Logo from '@/components/Logo.vue'
import SearchBox from '@/components/SearchBox.vue'
import TopBar from '@/components/TopBar.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import Icon from '@/components/Icon.vue'
import { t } from '@/lib/i18n'
import { api } from '@/lib/api'
import { wikiUne, type WikiUne } from '@/lib/wiki'

const router = useRouter()
const q = ref('')
const stats = ref<{ documents_indexes: number; domaines: number } | null>(null)
function go(query: string) { router.push({ path: '/recherche', query: { q: query } }) }
function goAi() { router.push({ path: '/ai', query: q.value.trim() ? { q: q.value.trim() } : {} }) }
const une = ref<WikiUne | null>(null)
const imgFail = ref<Set<string>>(new Set())
onMounted(async () => { try { stats.value = await api('/api/stats') } catch { stats.value = null } })
onMounted(async () => { une.value = await wikiUne() })
const shortcuts = [
  { key: 'images', icon: 'image', to: '/recherche?type=images', ready: true },
  { key: 'news', icon: 'news', to: '/recherche?type=news', ready: true },
  { key: 'videos', icon: 'video', to: '/recherche?type=videos', ready: true },
  { key: 'ai', icon: 'sparkle', to: '/ai', ready: true, label: 'IA' },
] as const
</script>

<template>
  <div class="home">
    <a href="#main" class="skip-link">Aller au contenu</a>
    <TopBar />
    <main id="main" class="hero">
      <h1 class="sr-only">COQORIKO — {{ t.slogan }}</h1>
      <Logo variant="hero" :height="88" class="logo" />
      <p class="slogan">{{ t.slogan }}</p>
      <div class="box"><SearchBox v-model="q" size="lg" autofocus @submit="go" /></div>
      <div class="cta">
        <button class="btn btn-primary" @click="q.trim() && go(q)">{{ t.search }}</button>
        <button class="btn ai" @click="goAi"><Icon name="sparkle" /> {{ t.ai }}</button>
      </div>
      <ul class="shortcuts">
        <li v-for="s in shortcuts" :key="s.key">
          <RouterLink v-if="s.ready && s.to" :to="s.to" class="sc">
            <span class="ic"><Icon :name="s.icon" :size="24" /></span><span>{{ ('label' in s && s.label) || t[s.key] }}</span>
          </RouterLink>
          <span v-else class="sc off" aria-disabled="true" :title="t.soon">
            <span class="ic"><Icon :name="s.icon" :size="24" /></span><span>{{ t[s.key] }}</span>
            <span class="badge">{{ t.soon }}</span>
          </span>
        </li>
      </ul>
      <p class="privacy"><Icon name="shield" :size="22" /> {{ t.yours }}</p>
      <p v-if="stats && stats.documents_indexes > 0" class="stats muted">
        Index COQORIKO : {{ stats.documents_indexes.toLocaleString('fr-FR') }} pages de {{ stats.domaines.toLocaleString('fr-FR') }} sites
      </p>
    </main>
    <section v-if="une && (une.lus?.length || une.image || une.actualites?.length)" class="une" aria-labelledby="une-t">
      <h2 id="une-t" class="une-h">À la une aujourd'hui</h2>
      <div class="une-grid">
        <article v-if="une.lus?.length" class="card blk">
          <h3>Les plus consultés</h3>
          <ol class="lus">
            <li v-for="a in une.lus" :key="a.title">
              <RouterLink :to="{ path: '/recherche', query: { q: a.title } }" class="lu">
                <img v-if="a.image && !imgFail.has(a.title)" :src="a.image" alt="" loading="lazy" @error="imgFail.add(a.title)" />
                <span v-else class="ph" aria-hidden="true">{{ a.title.charAt(0) }}</span>
                <span class="lt"><b>{{ a.title }}</b><span v-if="a.description">{{ a.description }}</span></span>
              </RouterLink>
            </li>
          </ol>
        </article>
        <div class="col">
          <article v-if="une.actualites?.length" class="card blk">
            <h3>Actualités</h3>
            <ul class="news">
              <li v-for="(n, i) in une.actualites" :key="i">
                <p>{{ n.text }}</p>
                <RouterLink v-for="l in n.links" :key="l" class="tag" :to="{ path: '/recherche', query: { q: l } }">{{ l }}</RouterLink>
              </li>
            </ul>
          </article>
          <article v-if="une.ce_jour?.length" class="card blk">
            <h3>Ce jour-là dans l'histoire</h3>
            <ul class="days">
              <li v-for="(e, i) in une.ce_jour" :key="i"><b>{{ e.year }}</b>
                <RouterLink v-if="e.title" :to="{ path: '/recherche', query: { q: e.title } }">{{ e.text }}</RouterLink><span v-else>{{ e.text }}</span></li>
            </ul>
          </article>
        </div>
        <article v-if="une.image && une.image.image && !imgFail.has('__img')" class="card blk pic">
          <h3>Image du jour</h3>
          <a :href="une.image.url" rel="noopener noreferrer"><img :src="une.image.image" :alt="une.image.description || une.image.title" loading="lazy" @error="imgFail.add('__img')" /></a>
          <p>{{ une.image.description }}</p>
          <p class="muted small">{{ une.image.artist }}<template v-if="une.image.licence"> — {{ une.image.licence }}</template></p>
        </article>
      </div>
      <p class="muted small src">Sélection de Wikipédia (licence <a :href="une.licence?.url" rel="noopener noreferrer license">{{ une.licence?.nom || 'CC BY-SA' }}</a>),
        chargée en direct par COQORIKO sans transmettre votre adresse IP{{ une.lus?.length ? ' ; « plus consultés » : la veille' : '' }}.</p>
    </section>
    <SiteFooter />
  </div>
</template>

<style scoped>
.home { min-height: 100dvh; display: flex; flex-direction: column; }
.hero { flex: 1; display: flex; flex-direction: column; align-items: center; padding: clamp(2rem, 9vh, 6rem) 1rem 3rem; position: relative; isolation: isolate; }
.hero::before { content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none;
  background: radial-gradient(ellipse 60% 45% at 50% 32%, color-mix(in srgb, var(--accent) 7%, transparent), transparent 72%); }
.logo { margin-bottom: .5rem; }
.slogan { font-size: clamp(1.35rem, 3.2vw, 1.7rem); color: var(--muted); margin: 1.4rem 0 1.8rem; letter-spacing: -.01em; }
.box { width: min(640px, 100%); }
.cta { display: flex; gap: .75rem; margin-top: 1.6rem; flex-wrap: wrap; justify-content: center; }
.cta .btn { min-width: 150px; padding-inline: 1.5rem; font-size: 1.05rem; }
.ai { background: var(--accent-soft); color: var(--accent); }
.shortcuts { list-style: none; padding: 0; margin: 2.4rem 0 0; display: grid; grid-template-columns: repeat(4, minmax(72px, 1fr)); gap: clamp(.75rem, 4vw, 2.5rem); }
.sc { display: flex; flex-direction: column; align-items: center; gap: .55rem; color: var(--fg-2); font-size: .95rem; position: relative; }
.sc:hover { text-decoration: none; color: var(--fg); }
.sc:hover .ic { background: var(--accent-soft); }
.sc.off { opacity: .55; cursor: default; }
.sc .badge { position: absolute; top: -8px; right: -12px; font-size: .58rem; }
.ic { display: grid; place-items: center; width: 60px; height: 60px; border-radius: 18px; background: var(--surface); border: 1px solid var(--border); color: var(--accent); box-shadow: 0 1px 2px rgb(16 24 40 / 5%); transition: background .15s, transform .15s, box-shadow .15s; }
.sc:hover .ic { transform: translateY(-2px); box-shadow: 0 6px 16px rgb(16 24 40 / 10%); }
.privacy { display: flex; align-items: center; gap: .6rem; margin-top: 3rem; color: var(--muted); font-size: 1.02rem; }
.privacy :deep(svg) { color: var(--accent); }
.stats { font-size: .82rem; margin-top: .5rem; }
.une { width: min(1180px, 100%); margin: 0 auto 3rem; padding: 0 1rem; }
.une-h { font-size: 1.25rem; margin: 0 0 1rem; }
.une-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1rem; align-items: start; }
.col { display: grid; gap: 1rem; }
.blk { padding: 1rem 1.15rem; }
.blk h3 { margin: 0 0 .7rem; font-size: 1rem; }
.lus { list-style: none; margin: 0; padding: 0; display: grid; gap: .15rem; }
.lu { display: flex; align-items: center; gap: .75rem; padding: .4rem; border-radius: 10px; color: var(--fg); }
.lu:hover { background: var(--surface-2); text-decoration: none; }
.lu img, .ph { width: 44px; height: 44px; border-radius: 8px; object-fit: cover; flex-shrink: 0; background: var(--surface-2); }
.ph { display: grid; place-items: center; font-weight: 700; color: var(--accent); }
.lt { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }
.lt span { font-size: .8rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.news, .days { list-style: none; margin: 0; padding: 0; display: grid; gap: .75rem; font-size: .92rem; }
.news p { margin: 0 0 .35rem; color: var(--fg-2); }
.tag { display: inline-block; margin: 0 .35rem .2rem 0; padding: .15rem .6rem; border-radius: 999px; background: var(--surface-2); font-size: .8rem; font-weight: 600; }
.days li { display: flex; gap: .7rem; }
.days b { color: var(--accent); min-width: 3rem; }
.pic img { width: 100%; border-radius: 10px; max-height: 320px; object-fit: cover; background: var(--surface-2); }
.pic p { margin: .5rem 0 0; font-size: .9rem; }
.small { font-size: .78rem; }
.src { margin-top: 1rem; }
</style>
