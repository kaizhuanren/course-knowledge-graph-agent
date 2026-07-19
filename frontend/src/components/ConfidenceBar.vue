<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ value: number; showValue?: boolean }>(), {
  showValue: true,
})

const ratio = computed(() => Math.max(0, Math.min(1, props.value)))
const tier = computed(() => {
  if (ratio.value >= 0.75) return 'high'
  if (ratio.value < 0.5) return 'low'
  return ''
})
const percent = computed(() => `${Math.round(ratio.value * 100)}%`)
</script>

<template>
  <span class="confidence-bar">
    <span class="confidence-bar__track">
      <span
        class="confidence-bar__fill"
        :class="tier"
        :style="{ width: percent }"
      />
    </span>
    <span v-if="showValue" class="confidence-bar__value">{{ percent }}</span>
  </span>
</template>
