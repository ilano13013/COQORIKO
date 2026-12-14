<script setup lang="ts">
// « Moteur pour votre site » : page de résultats hébergée d'un espace client.
// Elle réutilise le widget (public/widget.js) : un seul code de recherche pour les deux usages.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import Logo from '@/components/Logo.vue'

const props = defineProps<{ cle: string }>()
const nom = ref('')
const absent = ref(false)
let script: HTMLScriptElement | null = null

onMounted(async () => {
  try {
    const r = await fetch(`/api/site/${encodeURIComponent(props.cle)}/config`)
    if (!r.ok) { absent.value = true; return }
    const c = await r.json()
    nom.value = c.nom
    document.title = `Recherche — ${c.nom}`
  } catch { absent.value = true; return }
  script = document.createElement('script')
  script.src = '/widget.js'
  script.dataset.cle = props.cle
  script.dataset.cible = '#coqoriko-site'
  script.dataset.placeholder = `Rechercher sur ${nom.value}`
  document.body.appendChild(script)
})
onBeforeUnmount(() => script?.remove())
</script>

<template>
  <div class="sitepage">
    <main class="wrap">
      <p v-if="absent" class="muted">Cet espace de recherche n'existe pas ou a été désactivé.</p>
      <template v-else>
        <h1 v-if="nom">{{ nom }}</h1>
        <div id="coqoriko-site" />
      </template>
    </main>
    <footer class="foot">
      <RouterLink to="/" aria-label="COQORIKO, accueil"><Logo :height="22" /></RouterLink>
      <span>Moteur de recherche français, sans pistage.</span>
    </footer>
  </div>
</template>

<style scoped>
.sitepage { min-height: 100dvh; display: flex; flex-direction: column; background: var(--bg); color: var(--fg); }
.wrap { flex: 1; width: min(760px, 100%); margin: 0 auto; padding: 2rem clamp(1rem, 4vw, 1.5rem); }
h1 { font-size: 1.5rem; margin: 0 0 1rem; }
.foot { display: flex; align-items: center; gap: .8rem; justify-content: center; padding: 1rem; border-top: 1px solid var(--border);
  color: var(--muted); font-size: .85rem; flex-wrap: wrap; }
</style>
