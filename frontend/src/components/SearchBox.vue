<script setup lang="ts">
// Champ de recherche avec autocomplétion accessible (motif « combobox » WAI-ARIA 1.2).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '@/lib/i18n'
import Icon from './Icon.vue'

const props = defineProps<{ modelValue: string; size?: 'lg' | 'md'; autofocus?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: string): void; (e: 'submit', v: string): void }>()

const value = computed({ get: () => props.modelValue, set: (v: string) => emit('update:modelValue', v) })
const suggestions = ref<string[]>([])
const active = ref(-1)
const open = ref(false)
const listId = `sugg-${Math.random().toString(36).slice(2, 8)}`
let timer: number | undefined
let ctrl: AbortController | null = null

watch(() => props.modelValue, (v, old) => {
  if (v === old) return
  window.clearTimeout(timer)
  if (!v.trim()) { suggestions.value = []; open.value = false; return }
  timer = window.setTimeout(async () => {
    ctrl?.abort()
    ctrl = new AbortController()
    try {
      const r = await fetch(`/api/suggest?q=${encodeURIComponent(v)}`, { signal: ctrl.signal })
      if (!r.ok) return
      const j = await r.json()
      suggestions.value = (j.suggestions as string[]).filter((s) => s.toLowerCase() !== v.trim().toLowerCase())
      active.value = -1
      open.value = suggestions.value.length > 0 && document.activeElement === input.value
    } catch { /* requête annulée */ }
  }, 120)
})
onBeforeUnmount(() => { window.clearTimeout(timer); ctrl?.abort() })

const input = ref<HTMLInputElement | null>(null)

function submit(v?: string) {
  const q = (v ?? value.value).trim()
  if (v !== undefined) value.value = v
  open.value = false
  if (q) emit('submit', q)
}
function onKey(e: KeyboardEvent) {
  if (!open.value || !suggestions.value.length) {
    if (e.key === 'ArrowDown' && suggestions.value.length) { open.value = true; e.preventDefault() }
    return
  }
  if (e.key === 'ArrowDown') { active.value = (active.value + 1) % suggestions.value.length; e.preventDefault() }
  else if (e.key === 'ArrowUp') { active.value = active.value <= 0 ? suggestions.value.length - 1 : active.value - 1; e.preventDefault() }
  else if (e.key === 'Escape') { open.value = false; active.value = -1 }
  else if (e.key === 'Enter' && active.value >= 0) { e.preventDefault(); submit(suggestions.value[active.value]) }
}
function highlight(s: string) {
  const v = value.value.trim().toLowerCase()
  return s.toLowerCase().startsWith(v) ? [s.slice(0, v.length), s.slice(v.length)] : ['', s]
}
defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <form class="sb" :class="[size || 'md', { open: open && suggestions.length }]" role="search" @submit.prevent="submit()">
    <label :for="listId + '-in'" class="sr-only">{{ t.search }}</label>
    <span class="ico"><Icon name="search" :size="size === 'lg' ? 22 : 20" /></span>
    <input :id="listId + '-in'" ref="input" v-model="value" class="field" type="search" :placeholder="t.placeholder"
           autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="500" :autofocus="autofocus"
           role="combobox" aria-autocomplete="list" :aria-expanded="open && suggestions.length > 0" :aria-controls="listId"
           :aria-activedescendant="active >= 0 ? `${listId}-${active}` : undefined"
           @keydown="onKey" @focus="open = suggestions.length > 0" @blur="open = false" />
    <button v-if="value" type="button" class="clear" :aria-label="t.clear" @mousedown.prevent @click="value = ''; input?.focus()">
      <Icon name="close" :size="18" />
    </button>
    <button type="submit" class="go" :aria-label="t.search"><Icon name="arrow" :size="20" /></button>
    <ul v-show="open && suggestions.length" :id="listId" class="list" role="listbox">
      <li v-for="(s, i) in suggestions" :id="`${listId}-${i}`" :key="s" role="option" :aria-selected="i === active"
          :class="{ act: i === active }" @mousedown.prevent="submit(s)">
        <Icon name="search" :size="16" /><span><b>{{ highlight(s)[0] }}</b>{{ highlight(s)[1] }}</span>
      </li>
    </ul>
  </form>
</template>

<style scoped>
.sb { position: relative; display: flex; align-items: center; width: 100%; background: var(--surface);
  border: 1px solid var(--border-strong); border-radius: 999px; transition: box-shadow .15s, border-color .15s; }
.sb:hover { box-shadow: var(--shadow); }
.sb:focus-within { border-color: var(--accent); box-shadow: var(--shadow-lg); }
.sb.open { border-radius: 26px 26px 0 0; border-bottom-color: transparent; }
.sb.lg { min-height: 60px; }
.sb.md { min-height: 48px; }
.ico { display: flex; padding-left: 1.1rem; color: var(--muted); }
.field:focus-visible { box-shadow: none; }
.field { flex: 1; border: 0; background: transparent; outline: none; padding: 0 .75rem; height: 100%; min-height: inherit; font-size: 1.05rem; min-width: 0; }
.lg .field { font-size: 1.15rem; }
.field::-webkit-search-cancel-button { display: none; }
.clear, .go { display: flex; align-items: center; justify-content: center; border: 0; background: transparent; cursor: pointer;
  color: var(--muted); width: 44px; height: 44px; border-radius: 50%; }
.go { color: var(--accent); margin-right: .3rem; }
.clear:hover, .go:hover { background: var(--surface-2); }
.list { position: absolute; z-index: 30; top: 100%; left: -1px; right: -1px; margin: 0; padding: .4rem 0 .6rem; list-style: none;
  background: var(--surface); border: 1px solid var(--accent); border-top: 1px solid var(--border); border-radius: 0 0 26px 26px; box-shadow: var(--shadow-lg); }
.list li { display: flex; align-items: center; gap: .8rem; padding: .55rem 1.2rem; cursor: pointer; color: var(--fg-2); }
.list li b { font-weight: 400; color: var(--muted); }
.list li span { font-weight: 600; }
.list li.act, .list li:hover { background: var(--surface-2); }
.list li :deep(svg) { color: var(--muted); flex-shrink: 0; }
</style>
