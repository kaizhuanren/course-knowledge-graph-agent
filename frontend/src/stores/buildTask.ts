import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as buildApi from '@/api/build'
import type { BuildTaskOut, KGBuildRequest, TaskEventOut } from '@/types/api'

export interface TaskEventItem extends TaskEventOut {
  receivedAt: string
}

export const useBuildTaskStore = defineStore('buildTask', () => {
  const currentTask = ref<BuildTaskOut | null>(null)
  const events = ref<TaskEventItem[]>([])
  const streamStatus = ref<'idle' | 'connecting' | 'open' | 'closed' | 'error'>('idle')

  async function create(payload: KGBuildRequest) {
    const task = await buildApi.createBuildTask(payload)
    currentTask.value = task
    events.value = []
    return task
  }

  async function refresh(taskId: number) {
    const data = await buildApi.getBuildTask(taskId)
    currentTask.value = data
    return data
  }

  const MAX_EVENTS = 200

  async function fetchEvents(taskId: number, afterId = 0) {
    const list = await buildApi.listTaskEvents(taskId, afterId)
    if (afterId === 0) events.value = []
    for (const e of list) {
      if (events.value.some((existing) => existing.id === e.id)) continue
      events.value.push({ ...e, receivedAt: new Date().toISOString() })
    }
    // 限制内存中保存的事件数量，超出时丢弃最早的（保留 _done/_failed 等关键事件）
    if (events.value.length > MAX_EVENTS) {
      const overflow = events.value.length - MAX_EVENTS
      events.value.splice(0, overflow)
    }
    return events.value
  }

  function appendEvent(event: TaskEventOut) {
    if (events.value.some((e) => e.id === event.id)) return
    events.value.push({ ...event, receivedAt: new Date().toISOString() })
    // 限制内存中保存的事件数量，超出时丢弃最早的 batch 进度事件
    if (events.value.length > MAX_EVENTS) {
      // 优先保留非 _batch_done 的事件，丢弃最早的进度事件
      const overflow = events.value.length - MAX_EVENTS
      let dropped = 0
      for (let i = 0; i < events.value.length && dropped < overflow; i++) {
        if (events.value[i].event_type.endsWith('_batch_done')) {
          events.value.splice(i, 1)
          i--
          dropped++
        }
      }
      // 如果还需要丢，直接切头部
      if (events.value.length > MAX_EVENTS) {
        events.value.splice(0, events.value.length - MAX_EVENTS)
      }
    }
  }

  function clear() {
    currentTask.value = null
    events.value = []
    streamStatus.value = 'idle'
  }

  return {
    currentTask,
    events,
    streamStatus,
    create,
    refresh,
    fetchEvents,
    appendEvent,
    clear,
  }
})
