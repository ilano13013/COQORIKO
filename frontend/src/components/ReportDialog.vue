<script setup lang="ts">
import { ref, watch, nextTick } from 'vue'
import { api, ApiError } from '@/lib/api'

const props = defineProps<{ url: string | null }>()
const emit = defineEmits<{ (e: 'close'): void }>()
const reason = ref('spam')
const comment = ref('')
const msg = ref('')
const err = ref('')
const dlg = ref<HTMLDialogElement | null>(null)
const REASONS: [string, string][] = [['spam', 'Spam ou contenu artificiel'], ['malveillant', 'Site dangereux ou malveillant'],
  ['trompeur', 'Contenu trompeur'], ['illicite', 'Contenu illicite'], ['obsolete', 'Information obsolète'],
  ['vie-privee', 'Atteinte à la vie privée'], ['autre', 'Autre']]

watch(() => props.url, async (u) => {
  msg.value = ''; err.value = ''; comment.value = ''
  await nextTick()
  if (u) dlg.value?.showModal(); else dlg.value?.close()
})
async function send() {
  err.value = ''
  try {
    const r = await api<{ message: string }>('/api/report', { method: 'POST', body: { url: props.url, reason: reason.value, comment: comment.value } })
    msg.value = r.message
  } catch (e) { err.value = e instanceof ApiError ? e.message : 'Envoi impossible.' }
}
</script>
<template>
  <dialog ref="dlg" class="dlg card" aria-labelledby="rep-ttl" @close="emit('close')">
    <h2 id="rep-ttl">Signaler un résultat</h2>
    <p class="muted url">{{ url }}</p>
    <div v-if="msg" class="alert alert-ok" role="status">{{ msg }}</div>
    <form v-else @submit.prevent="send">
      <fieldset class="field">
        <legend class="sr-only">Motif</legend>
        <label v-for="[k, l] in REASONS" :key="k" class="opt"><input v-model="reason" type="radio" name="reason" :value="k" /> {{ l }}</label>
      </fieldset>
      <div class="field"><label for="rep-c">Précisions (facultatif)</label>
        <textarea id="rep-c" v-model="comment" class="input" rows="3" maxlength="2000" /></div>
      <p v-if="err" class="alert alert-error" role="alert">{{ err }}</p>
      <p class="muted small">Aucune donnée personnelle n'est requise. Votre signalement est examiné par l'équipe COQORIKO.</p>
      <div class="actions"><button type="button" class="btn btn-ghost" @click="emit('close')">Annuler</button>
        <button class="btn btn-primary">Envoyer</button></div>
    </form>
    <div v-if="msg" class="actions"><button class="btn" @click="emit('close')">Fermer</button></div>
  </dialog>
</template>
<style scoped>
.dlg { width: min(480px, 94vw); padding: 1.5rem; color: var(--fg); }
.dlg::backdrop { background: rgba(16, 24, 40, .5); }
h2 { margin: 0 0 .25rem; font-size: 1.2rem; }
.url { word-break: break-all; font-size: .85rem; }
fieldset { border: 0; padding: 0; }
.opt { display: flex; gap: .5rem; align-items: center; font-weight: 400; padding: .2rem 0; }
.actions { display: flex; justify-content: flex-end; gap: .5rem; margin-top: .5rem; }
.small { font-size: .82rem; }
</style>
