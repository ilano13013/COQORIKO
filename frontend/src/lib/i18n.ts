import { computed } from 'vue'
import { prefs } from './prefs'

const fr = {
  slogan: 'Cherchez librement.',
  placeholder: 'Que souhaitez-vous découvrir ?',
  search: 'Rechercher',
  ai: 'COQORIKO AI',
  madeIn: 'Conçu en France',
  mission: 'Notre mission',
  apps: 'Services COQORIKO',
  yours: 'Vos recherches vous appartiennent.',
  privacy: 'Confidentialité',
  independence: 'Indépendance',
  settings: 'Paramètres',
  theme: 'Changer de thème',
  all: 'Tout', images: 'Images', videos: 'Vidéos', news: 'Actualités', maps: 'Cartes', shopping: 'Shopping', documents: 'Documents',
  soon: 'Bientôt', beta: 'Bêta',
  results: (n: number, est: boolean, ms: number) => `${est ? 'Plus de ' : ''}${n.toLocaleString('fr-FR')} résultat${n > 1 ? 's' : ''} (${(ms / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 3 })} s)`,
  showingFor: 'Résultats pour',
  didYouMean: 'Essayez avec cette orthographe :',
  noResults: 'Aucun document de l’index COQORIKO ne correspond à votre recherche.',
  related: 'Recherches associées',
  report: 'Signaler', prev: 'Précédent', next: 'Suivant',
  anyLang: 'Toutes les langues', anyTime: 'Toutes les dates', day: 'Dernières 24 h', week: 'Semaine', month: 'Mois', year: 'Année',
  clear: 'Effacer',
}
type Dict = typeof fr
const en: Dict = {
  ...fr,
  slogan: 'Search freely.',
  placeholder: 'What would you like to discover?',
  search: 'Search',
  madeIn: 'Designed in France',
  mission: 'Our mission',
  apps: 'COQORIKO services',
  yours: 'Your searches belong to you.',
  privacy: 'Privacy', independence: 'Independence', settings: 'Settings', theme: 'Toggle theme',
  all: 'All', images: 'Images', videos: 'Videos', news: 'News', maps: 'Maps', shopping: 'Shopping', documents: 'Documents',
  soon: 'Soon', beta: 'Beta',
  results: (n: number, est: boolean, ms: number) => `${est ? 'Over ' : ''}${n.toLocaleString('en-GB')} result${n > 1 ? 's' : ''} (${(ms / 1000).toFixed(3)} s)`,
  showingFor: 'Showing results for', didYouMean: 'Did you mean:',
  noResults: 'No document in the COQORIKO index matches your search.',
  related: 'Related searches', report: 'Report', prev: 'Previous', next: 'Next',
  anyLang: 'Any language', anyTime: 'Any time', day: 'Past 24 h', week: 'Past week', month: 'Past month', year: 'Past year',
  clear: 'Clear',
}
export const t = computed<Dict>(() => (prefs.lang === 'en' ? en : fr))
