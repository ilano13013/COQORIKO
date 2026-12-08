// Statut réel de chaque service : aucun service non opérationnel n'est présenté comme disponible.
export type Status = 'disponible' | 'beta' | 'bientot'
export interface Service { key: string; name: string; to: string | null; status: Status; icon: string; desc: string }

export const SERVICES: Service[] = [
  { key: 'search', name: 'Search', to: '/', status: 'disponible', icon: 'search', desc: 'Recherche web sur l’index COQORIKO' },
  { key: 'ai', name: 'AI', to: '/ai', status: 'beta', icon: 'sparkle', desc: 'Réponses sourcées issues de l’index' },
  { key: 'images', name: 'Images', to: '/recherche?type=images', status: 'beta', icon: 'image', desc: 'Images des pages indexées' },
  { key: 'news', name: 'News', to: '/recherche?type=news', status: 'beta', icon: 'news', desc: 'Articles d’actualité indexés' },
  { key: 'videos', name: 'Videos', to: '/recherche?type=videos', status: 'beta', icon: 'video', desc: 'Vidéos référencées par les pages' },
  { key: 'webmaster', name: 'Webmaster', to: '/webmaster', status: 'beta', icon: 'globe', desc: 'Soumettre une URL, comprendre le robot' },
  { key: 'maps', name: 'Maps', to: null, status: 'bientot', icon: 'map', desc: 'Cartographie OpenStreetMap auto-hébergée' },
  { key: 'shopping', name: 'Shopping', to: null, status: 'bientot', icon: 'bag', desc: 'Comparaison de produits' },
  { key: 'knowledge', name: 'Knowledge', to: null, status: 'bientot', icon: 'book', desc: 'Fiches issues de données ouvertes' },
]
