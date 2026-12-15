<script setup lang="ts">
// Mode essai : bandeau au-dessus des résultats (export des avis, page manquante).
import { computed, ref } from 'vue'
import { sendAvis, type Avis } from '@/lib/trial'

const props = defineProps<{ query: string; avis: Avis[] }>()
const emit = defineEmits<{ changed: [] }>()
const missingUrl = ref('')
const msg = ref('')
const missing = computed(() => props.avis.filter((a) => a.kind === 'missing'))

function readable(u: string): string {
  try { return decodeURI(u) } catch { return u }
}

async function addMissing() {
  msg.value = ''
  let u = missingUrl.value.trim()
  if (!u) return
  if (!/^https?:\/\//i.test(u)) u = 'https://' + u
  try {
    const r = await sendAvis({ q: props.query, url: u, kind: 'missing' })
    missingUrl.value = ''
    msg.value = r.exploration
      ? 'Page attendue enregistrée et envoyée au robot : elle sera explorée dans les minutes qui viennent, avec la page d\'accueil du site, si le site l\'autorise (robots.txt). Relancez la recherche un peu plus tard.'
      : 'Page attendue enregistrée.'
    emit('changed')
  } catch (e) {
    msg.value = e instanceof Error ? e.message : 'Échec de l\'enregistrement.'
  }
}
</script>

<template>
  <aside class="trial" aria-label="Mode essai">
    <p class="head"><b>Mode essai</b> — notez les résultats (Bon, Moyen, KO) ; vos avis restent sur cet ordinateur.
      Télécharger : <a href="/api/feedback/export?format=md" download>rapport lisible (.md)</a> ·
      <a href="/api/feedback/export?format=json" download>jeu de jugements (.json)</a></p>
    <form class="miss" @submit.prevent="addMissing">
      <label for="miss-url">Une page aurait dû apparaître ?</label>
      <input id="miss-url" v-model="missingUrl" class="input sm" type="text" inputmode="url" placeholder="Collez son adresse (https://…)" maxlength="2048" />
      <button class="btn btn-sm" type="submit">Ajouter</button>
    </form>
    <p v-if="msg" class="msg" aria-live="polite">{{ msg }}</p>
    <ul v-if="missing.length" class="list">
      <li v-for="m in missing" :key="m.url">Attendue : <a :href="m.url" rel="noopener noreferrer">{{ readable(m.url) }}</a></li>
    </ul>
  </aside>
</template>

<style scoped>
.trial { border: 1px solid color-mix(in srgb, var(--accent) 18%, var(--border)); border-left: 4px solid var(--accent); background: var(--accent-soft); border-radius: 12px; padding: .65rem .9rem; margin: 0 0 1rem; font-size: .86rem; }
.head { margin: 0 0 .5rem; }
.miss { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem; }
.miss label { color: var(--fg-2); }
.miss .input { flex: 1; min-width: 12rem; }
.msg { margin: .4rem 0 0; color: var(--muted); }
.list { margin: .4rem 0 0; padding-left: 1.1rem; word-break: break-all; }
</style>
