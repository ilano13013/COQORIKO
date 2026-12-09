// Client de l'API COQORIKO (même origine — aucune requête vers un service tiers).

export interface Segment { t: string; h: boolean }
export interface WebResult {
  id: number
  url: string
  domain: string
  title: string
  title_segments: Segment[]
  snippet: string
  snippet_segments: Segment[]
  lang: string | null
  published_at: number | null
  date?: number | null
  category: string | null
  crawled_at: number | null
  score?: number
  features?: Record<string, number>
}
export interface ImageResult { image_url: string; alt: string; width: number | null; height: number | null; page_url: string; page_title: string; domain: string }
export interface VideoResult { video_url: string; title: string; duration: string | null; page_url: string; page_title: string; domain: string; published_at: number | null }
export interface SearchResponse<T = WebResult> {
  query: string
  results: T[]
  total: number
  page: number
  per_page: number
  took_ms: number
  corrected_query: string | null
  suggested_query: string | null
  intent: { principale?: string; scores?: Record<string, number>; site?: string }
  related: string[]
  vertical: string
  total_is_estimate: boolean
}
export interface AiAnswer {
  question: string
  mode: 'extractif' | 'generatif'
  answer: { text: string; citations: number[] }[]
  sources: { n: number; url: string; title: string; domain: string }[]
  message: string
  corrected_query: string | null
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

let csrfToken = ''
export function setCsrf(t: string) { csrfToken = t }

export async function api<T>(path: string, opts: { method?: string; body?: unknown; params?: Record<string, string | number | undefined | null> } = {}): Promise<T> {
  const url = new URL(path, window.location.origin)
  for (const [k, v] of Object.entries(opts.params || {})) if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v))
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  if (opts.method && opts.method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken
  const r = await fetch(url, { method: opts.method || 'GET', headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined, credentials: 'same-origin' })
  if (!r.ok) {
    let msg = `Erreur ${r.status}`
    try {
      const j = await r.json()
      if (typeof j.detail === 'string') msg = j.detail
      else if (Array.isArray(j.detail)) msg = 'Saisie invalide.'
    } catch { /* corps non JSON */ }
    throw new ApiError(r.status, msg)
  }
  return r.json() as Promise<T>
}

export function formatDate(ts: number | null | undefined, locale = 'fr-FR'): string {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' })
}

export function displayUrl(url: string): string[] {
  try {
    const u = new URL(url)
    const parts = u.pathname.split('/').filter(Boolean).map((p) => decodeURIComponent(p).replace(/\.(html?|php|aspx?)$/, ''))
    return [u.host.replace(/^www\./, ''), ...parts.slice(0, 3)]
  } catch {
    return [url]
  }
}
