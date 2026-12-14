<script setup lang="ts">
import { t } from '@/lib/i18n'
</script>
<template>
  <footer class="ft">
    <div class="row top"><span>France <span aria-hidden="true">🇫🇷</span></span><span class="sig">Français par nature. Universel par ambition.</span></div>
    <nav class="row links" aria-label="Pied de page">
      <RouterLink to="/pour-votre-site"><b>COQORIKO pour votre site</b></RouterLink>
      <RouterLink to="/confidentialite">{{ t.privacy }}</RouterLink>
      <RouterLink to="/independance">{{ t.independence }}</RouterLink>
      <RouterLink to="/classement">Classement</RouterLink>
      <RouterLink to="/robot">COQORIKOBot</RouterLink>
      <RouterLink to="/webmaster">Webmaster</RouterLink>
      <RouterLink to="/signalements">Signalements</RouterLink>
      <RouterLink to="/dereferencement">Déréférencement</RouterLink>
      <RouterLink to="/cgu">CGU</RouterLink>
      <RouterLink to="/mentions-legales">Mentions légales</RouterLink>
      <RouterLink to="/parametres">{{ t.settings }}</RouterLink>
    </nav>
  </footer>
</template>
<style scoped>
.ft { background: var(--bg-soft); border-top: 1px solid var(--border); font-size: .9rem; color: var(--muted); }
.row { display: flex; flex-wrap: wrap; gap: .4rem 1.4rem; padding: .9rem clamp(1rem, 3vw, 1.5rem); }
.top { justify-content: space-between; border-bottom: 1px solid var(--border); color: var(--fg-2); }
.sig { font-style: italic; }
.links a { color: var(--muted); }
.links a:hover { color: var(--fg); }
</style>
