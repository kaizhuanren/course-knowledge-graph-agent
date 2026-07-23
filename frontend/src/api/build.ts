import { http } from './request'
import type { BuildTaskOut, KGBuildRequest, TaskEventOut } from '@/types/api'

export function createBuildTask(payload: KGBuildRequest) {
  return http.post<BuildTaskOut>('/agent/kg-build', payload)
}

export function getBuildTask(taskId: number) {
  return http.get<BuildTaskOut>(`/agent/kg-build/${taskId}`)
}

export function getLatestBuildTask(courseId: number) {
  return http.get<BuildTaskOut | null>(`/agent/kg-build/courses/${courseId}/latest`)
}

export function listTaskEvents(taskId: number, afterId = 0) {
  return http.get<TaskEventOut[]>(`/agent/kg-build/${taskId}/events`, {
    params: { after_id: afterId },
  })
}

export function cancelBuildTask(taskId: number) {
  return http.post<BuildTaskOut>(`/agent/kg-build/${taskId}/cancel`)
}
