<script setup lang="ts">
import { prefs, toggleTheme } from '@/lib/prefs'
import { t } from '@/lib/i18n'
import AppsMenu from './AppsMenu.vue'
import Icon from './Icon.vue'
</script>
<template>
  <header class="topbar">
    <RouterLink to="/independance" class="made"><span aria-hidden="true">🇫🇷</span> {{ t.madeIn }}</RouterLink>
    <nav class="right" aria-label="Navigation principale">
      <RouterLink to="/pour-votre-site" class="lnk pro">Pour votre site</RouterLink>
      <RouterLink to="/mission" class="lnk">{{ t.mission }}</RouterLink>
      <button class="icon-btn" :aria-label="t.theme" :title="t.theme" @click="toggleTheme">
        <Icon :name="prefs.theme === 'dark' ? 'sun' : 'moon'" />
      </button>
      <AppsMenu />
      <RouterLink to="/parametres" class="icon-btn" :aria-label="t.settings" :title="t.settings"><Icon name="settings" /></RouterLink>
    </nav>
  </header>
</template>
<style scoped>
.topbar { display: flex; align-items: center; justify-content: space-between; padding: .6rem clamp(.75rem, 3vw, 1.5rem); gap: 1rem; }
.made { font-weight: 600; color: var(--accent); display: inline-flex; gap: .4rem; align-items: center; font-size: .95rem; }
.right { display: flex; align-items: center; gap: .15rem; }
.lnk { color: var(--fg-2); font-size: .95rem; margin-right: .4rem; }
.icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; border-radius: 50%;
  border: 0; background: transparent; color: var(--accent); cursor: pointer; }
.icon-btn:hover { background: var(--surface-2); text-decoration: none; }
.pro { font-weight: 600; color: var(--accent); }
@media (max-width: 560px) { .pro { display: none; } }
@media (max-width: 420px) { .lnk { display: none; } }
</style>
