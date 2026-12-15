<script setup lang="ts">
// Mode essai : « Bon / Moyen / KO » sous un résultat, avec un commentaire facultatif.
import { ref, watch } from 'vue'
import { GRADE_LABELS, sendAvis, type Avis } from '@/lib/trial'

const props = defineProps<{ query: string; url: string; rank: number; current?: Avis }>()
const grade = ref<number | null>(props.current?.grade ?? null)
const comment = ref(props.current?.comment ?? '')
const editing = ref(false)
const state = ref<'' | 'saving' | 'saved' | 'error'>('')
watch(() => props.current, (c) => { grade.value = c?.grade ?? null; comment.value = c?.comment ?? '' })

async function save(g: number, withComment = false) {
  grade.value = g
  state.value = 'saving'
  try {
    await sendAvis({ q: props.query, url: props.url, rank: props.rank, grade: g, comment: withComment ? comment.value : (props.current?.comment ?? comment.value) })
    state.value = 'saved'
    if (withComment) editing.value = false
  } catch {
    state.value = 'error'
  }
}
function pick(g: number) {
  save(g)
  editing.value = g < 2 // un résultat moyen ou KO : on propose d'expliquer pourquoi
}
</script>

<template>
  <div class="rate" :class="{ done: grade !== null || editing }" role="group" :aria-label="`Votre avis sur le résultat ${rank}`">
    <span class="lbl">Ce résultat :</span>
    <button v-for="g in [2, 1, 0]" :key="g" type="button" class="g" :class="[`g${g}`, { on: grade === g }]"
            :aria-pressed="grade === g" @click="pick(g)">{{ GRADE_LABELS[g] }}</button>
    <button v-if="grade !== null && !editing" type="button" class="lnk" @click="editing = true">
      {{ comment ? 'Modifier le commentaire' : 'Ajouter un commentaire' }}</button>
    <span class="st" aria-live="polite">{{ state === 'saved' ? 'Enregistré' : state === 'error' ? 'Échec de l\'enregistrement' : '' }}</span>
    <form v-if="editing && grade !== null" class="cmt" @submit.prevent="save(grade!, true)">
      <input v-model="comment" class="input sm" maxlength="1000"
             :placeholder="grade === 0 ? 'Pourquoi KO ? (hors sujet, page vide, doublon, trop bas…)' : 'Un commentaire ? (facultatif)'"
             :aria-label="`Commentaire sur le résultat ${rank}`" />
      <button class="btn btn-sm" type="submit">Enregistrer</button>
    </form>
  </div>
</template>

<style scoped>
.rate { display: flex; flex-wrap: wrap; align-items: center; gap: .35rem; margin-top: .45rem; font-size: .8rem; transition: opacity .15s; }
/* Sur ordinateur : discret tant qu'on ne survole pas le résultat (toujours visible au clavier et une fois noté). */
@media (hover: hover) {
  .rate:not(.done) { opacity: .35; }
  .rate:hover, .rate:focus-within { opacity: 1; }
}
.lbl { color: var(--muted); margin-right: .1rem; }
.g { border: 1px solid var(--border); background: transparent; color: var(--fg-2); border-radius: 999px; padding: .1rem .6rem; min-height: 26px; cursor: pointer; font-size: .78rem; transition: background .15s; }
.g:hover { background: var(--surface-2); }
.g2.on { background: var(--ok); border-color: var(--ok); color: #fff; }
.g1.on { background: var(--warn); border-color: var(--warn); color: #fff; }
.g0.on { background: var(--danger); border-color: var(--danger); color: #fff; }
.lnk { border: 0; background: none; color: var(--link); cursor: pointer; font-size: .82rem; padding: .15rem .3rem; }
.st { color: var(--muted); font-size: .78rem; }
.cmt { display: flex; gap: .4rem; width: 100%; margin-top: .25rem; }
.cmt .input { flex: 1; min-width: 0; }
</style>
