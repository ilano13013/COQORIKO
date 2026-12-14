// Wikipédia interrogée en direct par le serveur COQORIKO (rien n'est stocké, ni sur le disque ni dans le navigateur).
import { api, type Segment } from './api'

export interface WikiResult { url: string; title: string; description: string; snippet_segments: Segment[]; thumbnail: string | null; domain: string }
export interface WikiPanel { title: string; description: string; extract: string; url: string; image: string | null; image_ratio: number | null }
export interface Licence { nom: string; url: string }
export interface WikiLookup { source: string; licence?: Licence; results: WikiResult[]; panel: WikiPanel | null; desactive?: boolean }
export interface WikiUne {
  desactive?: boolean
  licence?: Licence
  date?: string
  lus?: { title: string; description: string; views: number | null; image: string | null }[]
  image?: { title: string; description: string; artist: string; licence: string; image: string | null; url: string } | null
  article?: { title: string; extract: string; image: string | null } | null
  actualites?: { text: string; links: string[] }[]
  ce_jour?: { year: number | null; text: string; title: string | null }[]
}

export const EMPTY: WikiLookup = { source: 'Wikipédia', results: [], panel: null }

export async function wikiLookup(q: string): Promise<WikiLookup> {
  try { return await api<WikiLookup>('/api/wiki', { params: { q } }) } catch { return EMPTY }
}
export async function wikiUne(): Promise<WikiUne | null> {
  try { const d = await api<WikiUne>('/api/wiki/une'); return d.desactive ? null : d } catch { return null }
}
