<script setup lang="ts">
// Fiche d'identité (à droite des résultats) : résumé de l'article Wikipédia correspondant à la recherche.
import { ref } from 'vue'
import Icon from '@/components/Icon.vue'
import type { Licence, WikiPanel } from '@/lib/wiki'

defineProps<{ panel: WikiPanel; licence?: Licence }>()
const imgOk = ref(true)
</script>

<template>
  <aside class="kp card" aria-label="Fiche Wikipédia">
    <img v-if="panel.image && imgOk" class="kp-img" :src="panel.image" :alt="panel.title" loading="lazy" @error="imgOk = false" />
    <div class="kp-body">
      <h2 class="kp-title">{{ panel.title }}</h2>
      <p v-if="panel.description" class="kp-desc">{{ panel.description }}</p>
      <p class="kp-extract">{{ panel.extract }}</p>
      <a class="kp-link" :href="panel.url" rel="noopener noreferrer">Lire l'article sur Wikipédia <Icon name="external" :size="15" /></a>
      <p class="kp-src">Source : Wikipédia<template v-if="licence">, licence <a :href="licence.url" rel="noopener noreferrer license">{{ licence.nom }}</a></template>.
        Interrogée en direct, sans transmettre votre adresse IP.</p>
    </div>
  </aside>
</template>

<style scoped>
.kp { overflow: hidden; padding: 0; }
.kp-img { display: block; width: 100%; max-height: min(300px, 45vw); object-fit: cover; background: var(--surface-2); }
.kp-body { padding: 1rem 1.2rem 1.1rem; }
.kp-title { margin: 0; font-size: 1.5rem; line-height: 1.2; }
.kp-desc { margin: .2rem 0 0; color: var(--muted); font-size: .92rem; }
.kp-extract { margin: .8rem 0; font-size: .95rem; color: var(--fg-2); line-height: 1.55; }
.kp-link { display: inline-flex; align-items: center; gap: .3rem; font-weight: 600; }
.kp-src { margin: .9rem 0 0; font-size: .75rem; color: var(--muted); }
</style>
