import { http } from './request'
import type { LLMConfigOut } from '@/types/api'

export interface LLMConfigPayload {
  provider: string
  capability?: string
  model_name: string
  base_url?: string
  api_key?: string
  temperature?: number
  max_tokens?: number
  is_default?: boolean
  is_active?: boolean
}

export function listLLMConfigs(capability?: string) {
  return http.get<LLMConfigOut[]>('/llm-configs', {
    params: capability ? { capability } : {},
  })
}

export function createLLMConfig(payload: LLMConfigPayload) {
  return http.post<LLMConfigOut>('/llm-configs', payload)
}

export function updateLLMConfig(id: number, payload: Partial<LLMConfigPayload>) {
  return http.put<LLMConfigOut>(`/llm-configs/${id}`, payload)
}

export function deleteLLMConfig(id: number) {
  return http.delete<{ message: string }>(`/llm-configs/${id}`)
}

export function setDefaultLLMConfig(id: number) {
  return http.post<LLMConfigOut>(`/llm-configs/${id}/set-default`)
}

export function testLLMConfig(id: number) {
  return http.post<{
    ok: boolean
    message: string
    provider: string
    model_name: string
    preview?: string
    dimensions?: number
  }>(`/llm-configs/${id}/test`)
}
