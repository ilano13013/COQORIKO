<script setup lang="ts">
// Histogramme mono-série (pas de légende) : barres fines, extrémités arrondies 4 px, espace 2 px,
// infobulle au survol ET au focus clavier, vue tableau accessible.
import { computed, ref } from 'vue'

const props = defineProps<{ title: string; points: { label: string; value: number }[]; unit?: string }>()
const W = 640, H = 170, PAD_L = 36, PAD_B = 22, PAD_T = 10
const hover = ref<number | null>(null)
const showTable = ref(false)
const max = computed(() => Math.max(1, ...props.points.map((p) => p.value)))
const nice = computed(() => { const m = max.value; const p = 10 ** Math.floor(Math.log10(m)); return Math.ceil(m / p) * p })
const bw = computed(() => (W - PAD_L) / Math.max(1, props.points.length))
const y = (v: number) => PAD_T + (H - PAD_T - PAD_B) * (1 - v / nice.value)
const total = computed(() => props.points.reduce((a, p) => a + p.value, 0))
function barPath(i: number, v: number) {
  const x = PAD_L + i * bw.value + 1, w = Math.max(1, bw.value - 2), top = y(v), base = H - PAD_B
  const r = Math.min(4, w / 2, base - top)
  if (v <= 0) return ''
  return `M${x},${base}V${top + r}Q${x},${top} ${x + r},${top}H${x + w - r}Q${x + w},${top} ${x + w},${top + r}V${base}Z`
}
</script>
<template>
  <figure class="chart card">
    <figcaption><span class="t">{{ title }}</span><span class="tot num">Total : {{ total.toLocaleString('fr-FR') }}</span>
      <button class="btn btn-sm btn-ghost" :aria-pressed="showTable" @click="showTable = !showTable">{{ showTable ? 'Graphique' : 'Tableau' }}</button></figcaption>
    <div v-if="!showTable" class="plot">
      <svg :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="`${title} : total ${total}`" preserveAspectRatio="none">
        <g class="grid">
          <line v-for="f in [0, .5, 1]" :key="f" :x1="PAD_L" :x2="W" :y1="y(nice * f)" :y2="y(nice * f)" />
          <text v-for="f in [0, .5, 1]" :key="'t' + f" :x="PAD_L - 6" :y="y(nice * f) + 4" text-anchor="end">{{ Math.round(nice * f) }}</text>
        </g>
        <g>
          <g v-for="(p, i) in points" :key="i" tabindex="0" class="hit" :aria-label="`${p.label} : ${p.value}`"
             @mouseenter="hover = i" @mouseleave="hover = null" @focus="hover = i" @blur="hover = null">
            <rect :x="PAD_L + i * bw" :y="PAD_T" :width="bw" :height="H - PAD_T - PAD_B" fill="transparent" />
            <path :d="barPath(i, p.value)" class="bar" :class="{ on: hover === i }" />
          </g>
        </g>
        <text v-for="(p, i) in points" v-show="i % Math.ceil(points.length / 8) === 0" :key="'x' + i" class="xl"
              :x="PAD_L + i * bw + bw / 2" :y="H - 6" text-anchor="middle">{{ p.label }}</text>
      </svg>
      <div v-if="hover !== null" class="tip" role="status" :style="{ left: `${((PAD_L + hover * bw + bw / 2) / W) * 100}%` }">
        <b class="num">{{ points[hover].value.toLocaleString('fr-FR') }}{{ unit || '' }}</b><span>{{ points[hover].label }}</span>
      </div>
    </div>
    <div v-else class="tbl"><table class="table"><thead><tr><th>Heure</th><th>Valeur</th></tr></thead>
      <tbody><tr v-for="p in points" :key="p.label"><td>{{ p.label }}</td><td class="num">{{ p.value }}</td></tr></tbody></table></div>
  </figure>
</template>
<style scoped>
.chart { margin: 0; padding: 1rem 1.1rem; }
figcaption { display: flex; align-items: center; gap: .8rem; margin-bottom: .5rem; }
.t { font-weight: 600; }
.tot { color: var(--muted); font-size: .85rem; margin-left: auto; }
.plot { position: relative; }
svg { width: 100%; height: 170px; display: block; overflow: visible; }
.grid line { stroke: var(--border); stroke-width: 1; }
.grid text, .xl { fill: var(--muted); font-size: 10px; }
.bar { fill: #2747c9; transition: opacity .1s; }
[data-theme='dark'] .bar { fill: #6f8cff; }
.bar.on { opacity: .75; }
.hit { outline: none; cursor: default; }
.hit:focus .bar { stroke: var(--fg); stroke-width: 1.5; }
.tip { position: absolute; top: -6px; transform: translate(-50%, -100%); background: var(--surface); border: 1px solid var(--border);
  box-shadow: var(--shadow); border-radius: 10px; padding: .35rem .6rem; font-size: .8rem; display: flex; flex-direction: column; pointer-events: none; white-space: nowrap; }
.tip span { color: var(--muted); }
.tbl { max-height: 220px; overflow: auto; }
</style>
