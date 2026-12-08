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

const router = useRouter()
const q = ref('')
const stats = ref<{ documents_indexes: number; domaines: number } | null>(null)
function go(query: string) { router.push({ path: '/recherche', query: { q: query } }) }
function goAi() { router.push({ path: '/ai', query: q.value.trim() ? { q: q.value.trim() } : {} }) }
onMounted(async () => { try { stats.value = await api('/api/stats') } catch { stats.value = null } })
const shortcuts = [
  { key: 'images', icon: 'image', to: '/recherche?type=images', ready: true },
  { key: 'news', icon: 'news', to: '/recherche?type=news', ready: true },
  { key: 'maps', icon: 'map', to: null, ready: false },
  { key: 'shopping', icon: 'bag', to: null, ready: false },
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
            <span class="ic"><Icon :name="s.icon" :size="24" /></span><span>{{ t[s.key] }}</span>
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
    <SiteFooter />
  </div>
</template>

<style scoped>
.home { min-height: 100dvh; display: flex; flex-direction: column; }
.hero { flex: 1; display: flex; flex-direction: column; align-items: center; padding: clamp(2rem, 9vh, 6rem) 1rem 3rem; }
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
.ic { display: grid; place-items: center; width: 64px; height: 64px; border-radius: 20px; background: var(--surface-2); color: var(--accent); transition: background .15s; }
.privacy { display: flex; align-items: center; gap: .6rem; margin-top: 3rem; color: var(--muted); font-size: 1.02rem; }
.privacy :deep(svg) { color: var(--accent); }
.stats { font-size: .82rem; margin-top: .5rem; }
</style>
