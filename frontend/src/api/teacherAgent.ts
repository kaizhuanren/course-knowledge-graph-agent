import { http } from '@/api/request'

export interface AdjustRequest {
  course_id: number
  version_id?: number
  message: string
  history?: Array<{ role: string; content: string }>
  model_config_id?: number
}

export interface AdjustResponse {
  reply: string
  tool_log: Array<{
    name: string
    arguments: Record<string, any>
    result: { ok: boolean; data?: any; error?: string }
  }>
  iterations: number
}

export function adjust(payload: AdjustRequest) {
  return http.post<AdjustResponse>('/agent/teacher/adjust', payload)
}