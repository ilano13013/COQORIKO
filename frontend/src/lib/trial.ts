// Mode essai : notation des résultats par la personne qui teste COQORIKO sur son ordinateur.
// Actif seulement si le serveur a été lancé avec « coqoriko essai » (COQORIKO_FEEDBACK=1).
import { ref } from 'vue'
import { api } from './api'

export const trial = ref(false)
let loaded: Promise<void> | null = null

export function loadTrial(): Promise<void> {
  loaded ??= api<{ essai: boolean }>('/api/config').then((c) => { trial.value = !!c.essai }).catch(() => { trial.value = false })
  return loaded
}

export type Avis = { kind: 'result' | 'missing'; url: string; grade: number | null; comment: string | null }
export const GRADE_LABELS: Record<number, string> = { 2: 'Bon', 1: 'Moyen', 0: 'KO' }

export async function fetchAvis(q: string): Promise<Avis[]> {
  return (await api<{ avis: Avis[] }>('/api/feedback', { params: { q } })).avis
}

export async function sendAvis(body: { q: string; url: string; kind?: 'result' | 'missing'; rank?: number; grade?: number; comment?: string }): Promise<{ ok: boolean; exploration?: boolean }> {
  return await api<{ ok: boolean; exploration?: boolean }>('/api/feedback', { method: 'POST', body })
}
