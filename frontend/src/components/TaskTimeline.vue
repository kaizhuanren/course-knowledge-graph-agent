<script setup lang="ts">
import { computed } from 'vue'
import { formatDate } from '@/utils/format'
import type { TaskEventOut } from '@/types/api'

const props = defineProps<{ events: TaskEventOut[] }>()

interface StageDef {
  key: string
  label: string
  timestamp?: string
  state: 'done' | 'running' | 'pending' | 'failed'
}

const STAGE_ORDER = [
  { key: 'parse', label: '文档解析' },
  { key: 'kp_extraction', label: '知识点抽取' },
  { key: 'relation', label: '关系构建' },
  { key: 'dedup', label: '去重合并' },
  { key: 'validation', label: '质量检测' },
  { key: 'review', label: '等待审核' },
]

const stages = computed<StageDef[]>(() => {
  const map = new Map<string, StageDef>()
  STAGE_ORDER.forEach((s) => {
    map.set(s.key, { ...s, state: 'pending' })
  })

  let failed = false
  for (const ev of props.events) {
    const stageKey = ev.stage || ev.event_type
    const def = map.get(stageKey)
    if (!def) continue
    def.timestamp = ev.created_at
    if (ev.event_type === 'task_failed' || ev.event_type.endsWith('_failed') || failed) {
      def.state = 'failed'
      failed = true
    } else if (ev.event_type.endsWith('_started') || ev.event_type === 'llm_extraction' || ev.event_type === 'llm_relation_analysis') {
      def.state = 'running'
    } else if (ev.event_type.endsWith('_done') || ev.event_type.endsWith('_skipped') || ev.event_type === 'review_ready') {
      def.state = 'done'
    }
  }
  // fall back: if events arrived but no stage_started explicitly, mark running
  if (!failed) {
    const running = [...map.values()].find((s) => s.state === 'running')
    if (!running) {
      const lastDone = [...map.values()].filter((s) => s.state === 'done').pop()
      if (lastDone) {
        const idx = STAGE_ORDER.findIndex((s) => s.key === lastDone.key)
        const next = STAGE_ORDER[idx + 1]
        if (next) map.get(next.key)!.state = 'running'
      }
    }
  }
  return [...map.values()]
})

function stateClass(state: StageDef['state']) {
  return `is-${state}`
}
</script>

<template>
  <div class="task-timeline">
    <el-timeline>
      <el-timeline-item
        v-for="s in stages"
        :key="s.key"
        :timestamp="formatDate(s.timestamp, false)"
        :type="s.state === 'failed' ? 'danger' : s.state === 'running' ? 'primary' : s.state === 'done' ? 'success' : 'info'"
        :hollow="s.state === 'pending'"
      >
        <div class="task-timeline__row" :class="stateClass(s.state)">
          <span class="task-timeline__label">{{ s.label }}</span>
          <span class="task-timeline__state">
            <template v-if="s.state === 'done'">已完成</template>
            <template v-else-if="s.state === 'running'">进行中</template>
            <template v-else-if="s.state === 'failed'">失败</template>
            <template v-else>等待</template>
          </span>
        </div>
      </el-timeline-item>
    </el-timeline>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.task-timeline {
  &__row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  &__label {
    font-weight: 500;
    color: $color-text-primary;
  }

  &__state {
    color: $color-text-secondary;
    font-size: $font-size-help;
  }

  .is-failed .task-timeline__label {
    color: $color-danger;
  }
  .is-running .task-timeline__label {
    color: $color-primary;
  }
  .is-done .task-timeline__state {
    color: $color-success;
  }
}
</style>
