<script setup lang="ts">
import { computed } from 'vue'
import { STATUS_LABEL, STATUS_TAG_TYPE } from '@/utils/constants'

const props = defineProps<{ status: string; size?: 'small' | 'default' | 'large' }>()

const type = computed(() => STATUS_TAG_TYPE[props.status] || 'info')
const label = computed(() => STATUS_LABEL[props.status] || props.status)
</script>

<template>
  <el-tag :type="type" :size="size ?? 'small'" effect="light" round class="status-tag">
    <span class="status-dot" :style="{ background: `var(--el-color-${type})` }" />
    {{ label }}
  </el-tag>
</template>

<style scoped lang="scss">
.status-tag {
  font-weight: 500;
  white-space: nowrap;
}
</style>
