<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { SERVICES } from '@/lib/services'
import { t } from '@/lib/i18n'
import Icon from './Icon.vue'

const open = ref(false)
const root = ref<HTMLElement | null>(null)
function onDoc(e: MouseEvent) { if (root.value && !root.value.contains(e.target as Node)) open.value = false }
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') open.value = false }
onMounted(() => { document.addEventListener('click', onDoc); document.addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('click', onDoc); document.removeEventListener('keydown', onKey) })
</script>
<template>
  <div ref="root" class="apps">
    <button class="icon-btn" :aria-label="t.apps" :aria-expanded="open" aria-haspopup="true" @click="open = !open">
      <Icon name="grid" />
    </button>
    <div v-if="open" class="panel card" role="menu" :aria-label="t.apps">
      <p class="ttl">{{ t.apps }}</p>
      <div class="grid">
        <template v-for="s in SERVICES" :key="s.key">
          <RouterLink v-if="s.to" :to="s.to" class="tile" role="menuitem" @click="open = false">
            <span class="ic"><Icon :name="s.icon" :size="22" /></span>
            <span class="nm">{{ s.name }}</span>
            <span v-if="s.status === 'beta'" class="badge badge-beta">{{ t.beta }}</span>
          </RouterLink>
          <span v-else class="tile off" role="menuitem" aria-disabled="true" :title="s.desc">
            <span class="ic"><Icon :name="s.icon" :size="22" /></span>
            <span class="nm">{{ s.name }}</span>
            <span class="badge">{{ t.soon }}</span>
          </span>
        </template>
      </div>
    </div>
  </div>
</template>
<style scoped>
.apps { position: relative; }
.icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; border-radius: 50%;
  border: 0; background: transparent; color: var(--accent); cursor: pointer; }
.icon-btn:hover { background: var(--surface-2); }
.panel { position: absolute; right: 0; top: 52px; width: min(340px, 92vw); padding: 1rem; z-index: 50; box-shadow: var(--shadow-lg); }
.ttl { margin: 0 0 .75rem; font-weight: 600; font-size: .9rem; color: var(--muted); }
.grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: .4rem; }
.tile { display: flex; flex-direction: column; align-items: center; gap: .3rem; padding: .7rem .3rem; border-radius: 14px; color: var(--fg); text-align: center; }
.tile:hover { background: var(--surface-2); text-decoration: none; }
.tile.off { opacity: .6; cursor: default; }
.tile.off:hover { background: transparent; }
.ic { display: grid; place-items: center; width: 46px; height: 46px; border-radius: 14px; background: var(--accent-soft); color: var(--accent); }
.nm { font-size: .85rem; font-weight: 600; }
.badge { font-size: .6rem; padding: .05rem .4rem; }
</style>
