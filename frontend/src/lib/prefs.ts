// Préférences locales (stockées uniquement dans le navigateur, jamais transmises au serveur).
import { reactive, watch } from 'vue'

export type Theme = 'light' | 'dark'
export interface Prefs { theme: Theme; lang: 'fr' | 'en'; perPage: number; newTab: boolean; showImages: boolean; resultLang: string }

function load(): Prefs {
  const dflt: Prefs = {
    theme: (document.documentElement.dataset.theme as Theme) || 'light',
    lang: 'fr',
    perPage: 10, newTab: false, showImages: true, resultLang: '',
  }
  try {
    const raw = localStorage.getItem('cq-prefs')
    if (raw) return { ...dflt, ...JSON.parse(raw), theme: dflt.theme }
  } catch { /* stockage indisponible */ }
  return dflt
}

export const prefs = reactive<Prefs>(load())

watch(prefs, (p) => {
  try {
    const { theme, ...rest } = p
    localStorage.setItem('cq-prefs', JSON.stringify(rest))
    localStorage.setItem('cq-theme', theme)
  } catch { /* stockage indisponible */ }
  document.documentElement.dataset.theme = p.theme
  document.documentElement.lang = p.lang
}, { deep: true, immediate: true })

export function toggleTheme() { prefs.theme = prefs.theme === 'dark' ? 'light' : 'dark' }
