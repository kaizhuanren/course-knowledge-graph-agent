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

  async function fetchEvents(taskId: number, afterId = 0) {
    const list = await buildApi.listTaskEvents(taskId, afterId)
    if (afterId === 0) events.value = []
    list.forEach((e) => {
      events.value.push({ ...e, receivedAt: new Date().toISOString() })
    })
    return events.value
  }

  function appendEvent(event: TaskEventOut) {
    if (events.value.some((e) => e.id === event.id)) return
    events.value.push({ ...event, receivedAt: new Date().toISOString() })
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
