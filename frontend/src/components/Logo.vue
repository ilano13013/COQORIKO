<script setup lang="ts">
import { computed } from 'vue'
import { prefs } from '@/lib/prefs'
import wordLight from '@brand/logos/coqoriko-wordmark.svg?url'
import wordDark from '@brand/logos/coqoriko-wordmark-dark.svg?url'
import symLight from '@brand/logos/coqoriko-symbol.svg?url'
import symDark from '@brand/logos/coqoriko-symbol-dark.svg?url'

const props = defineProps<{ variant?: 'wordmark' | 'symbol' | 'compact' | 'hero'; height?: number }>()
const dark = computed(() => prefs.theme === 'dark')
</script>
<template>
  <span class="logo" :class="props.variant || 'compact'">
    <template v-if="props.variant === 'hero'">
      <img :src="dark ? symDark : symLight" alt="" class="sym" :style="{ height: (props.height || 96) + 'px' }" />
      <img :src="dark ? wordDark : wordLight" alt="coqoriko." class="word" :style="{ height: (props.height || 96) * 0.82 + 'px' }" />
    </template>
    <img v-else-if="props.variant === 'symbol'" :src="dark ? symDark : symLight" alt="COQORIKO" :style="{ height: (props.height || 32) + 'px' }" />
    <img v-else-if="props.variant === 'wordmark'" :src="dark ? wordDark : wordLight" alt="coqoriko." :style="{ height: (props.height || 28) + 'px' }" />
    <template v-else>
      <img :src="dark ? symDark : symLight" alt="" :style="{ height: (props.height || 32) + 'px' }" />
      <img :src="dark ? wordDark : wordLight" alt="coqoriko." :style="{ height: (props.height || 32) * 0.72 + 'px' }" />
    </template>
  </span>
</template>
<style scoped>
.logo { display: inline-flex; align-items: center; gap: .45rem; }
.logo.hero { flex-direction: column; gap: .35rem; }
.logo img { display: block; width: auto; }
</style>
