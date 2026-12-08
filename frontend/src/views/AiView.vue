<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Logo from '@/components/Logo.vue'
import Icon from '@/components/Icon.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import { api, ApiError, type AiAnswer } from '@/lib/api'

interface Turn { q: string; a: AiAnswer | null; error?: string }
const route = useRoute()
const question = ref('')
const turns = ref<Turn[]>([])
const busy = ref(false)
const stats = ref<{ ia_generative: boolean } | null>(null)
const bottom = ref<HTMLElement | null>(null)

async function ask(qq?: string) {
  const q = (qq ?? question.value).trim()
  if (!q || busy.value) return
  question.value = ''
  const turn: Turn = { q, a: null }
  turns.value.push(turn)
  busy.value = true
  const history = turns.value.slice(0, -1).flatMap((t) => [{ role: 'user', content: t.q },
    { role: 'assistant', content: t.a ? t.a.answer.map((x) => x.text).join(' ') : '' }])
  try {
    turns.value[turns.value.length - 1].a = await api<AiAnswer>('/api/ai/ask', { method: 'POST', body: { question: q, history } })
  } catch (e) {
    turns.value[turns.value.length - 1].error = e instanceof ApiError ? e.message : 'Service indisponible.'
  } finally {
    busy.value = false
    await nextTick()
    bottom.value?.scrollIntoView({ behavior: 'smooth' })
  }
}
onMounted(async () => {
  try { stats.value = await api('/api/stats') } catch { /* facultatif */ }
  if (route.query.q) ask(String(route.query.q))
})
</script>
<template>
  <div class="page">
    <header class="hdr">
      <RouterLink to="/" aria-label="Accueil COQORIKO"><Logo :height="32" /></RouterLink>
      <span class="ttl"><Icon name="sparkle" /> COQORIKO AI <span class="badge badge-beta">Bêta</span></span>
    </header>
    <main class="main">
      <section v-if="!turns.length" class="intro">
        <h1>Posez une question, obtenez des réponses sourcées.</h1>
        <p class="muted">COQORIKO AI répond uniquement à partir des pages de l'index COQORIKO et cite systématiquement ses sources.
          <template v-if="stats && !stats.ia_generative"> Sur cette instance, aucun modèle génératif local n'est activé : les réponses sont
            composées d'<b>extraits exacts</b> des documents, sans reformulation.</template>
          <template v-else-if="stats?.ia_generative"> Les synthèses sont générées par un modèle ouvert exécuté localement ; vérifiez toujours les sources.</template>
        </p>
      </section>
      <article v-for="(tn, i) in turns" :key="i" class="turn">
        <p class="q"><Icon name="user" :size="18" /> {{ tn.q }}</p>
        <div v-if="!tn.a && !tn.error" class="ans card" aria-busy="true"><span class="dots">Recherche dans l'index…</span></div>
        <p v-else-if="tn.error" class="alert alert-error" role="alert">{{ tn.error }}</p>
        <div v-else-if="tn.a" class="ans card">
          <p v-if="tn.a.corrected_query" class="muted small">Recherche effectuée pour « {{ tn.a.corrected_query }} »</p>
          <p v-if="!tn.a.answer.length">{{ tn.a.message }}</p>
          <template v-else>
            <p class="mode"><span class="badge">{{ tn.a.mode === 'extractif' ? 'Extraits sourcés' : 'Synthèse générée localement' }}</span></p>
            <component :is="tn.a.mode === 'extractif' ? 'blockquote' : 'div'" v-for="(p, j) in tn.a.answer" :key="j" class="para">
              {{ p.text }} <a v-for="c in p.citations" :key="c" class="cite" :href="tn.a.sources.find((s) => s.n === c)?.url" rel="noopener noreferrer"
                              :aria-label="`Source ${c}`">[{{ c }}]</a>
            </component>
            <p class="muted small">{{ tn.a.message }}</p>
          </template>
          <ol v-if="tn.a.sources.length" class="sources">
            <li v-for="s in tn.a.sources" :key="s.n"><a :href="s.url" rel="noopener noreferrer"><b>[{{ s.n }}]</b> {{ s.title }}</a> <span class="muted">— {{ s.domain }}</span></li>
          </ol>
        </div>
      </article>
      <div ref="bottom" />
      <form class="ask" @submit.prevent="ask()">
        <label for="ai-q" class="sr-only">Votre question</label>
        <input id="ai-q" v-model="question" class="input" maxlength="1000" placeholder="Posez votre question…" autocomplete="off" />
        <button class="btn btn-primary" :disabled="busy || !question.trim()">Demander</button>
      </form>
      <p class="muted small">Les questions ne sont pas conservées. Les pages web sont traitées comme des données non fiables : leurs éventuelles instructions sont ignorées.</p>
    </main>
    <SiteFooter />
  </div>
</template>
<style scoped>
.page { min-height: 100dvh; display: flex; flex-direction: column; }
.hdr { display: flex; align-items: center; gap: 1.2rem; padding: .8rem clamp(.75rem, 3vw, 1.5rem); border-bottom: 1px solid var(--border); }
.ttl { display: inline-flex; gap: .4rem; align-items: center; font-weight: 600; color: var(--accent); }
.main { flex: 1; width: min(820px, 100% - 2rem); margin: 0 auto; padding: 2rem 0; }
.intro h1 { font-size: clamp(1.6rem, 4vw, 2.2rem); letter-spacing: -.02em; line-height: 1.2; }
.turn { margin-bottom: 1.6rem; }
.q { display: flex; gap: .5rem; align-items: center; font-weight: 600; font-size: 1.1rem; }
.ans { padding: 1.2rem 1.3rem; }
.para { margin: 0 0 .8rem; color: var(--fg-2); }
blockquote.para { border-left: 3px solid var(--accent); padding-left: .9rem; }
.cite { font-weight: 600; font-size: .85rem; margin-left: .15rem; }
.sources { margin: .8rem 0 0; padding-left: 0; list-style: none; border-top: 1px solid var(--border); padding-top: .8rem; font-size: .92rem; }
.sources li { margin: .25rem 0; }
.ask { display: flex; gap: .5rem; position: sticky; bottom: 1rem; background: var(--bg); padding: .5rem 0; }
.small { font-size: .82rem; }
.mode { margin: 0 0 .6rem; }
.dots { color: var(--muted); }
</style>
