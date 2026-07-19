import { http } from './request'
import type { AgentConfigOut, AgentConfigPayload } from '@/types/api'

export function listAgentConfigs(activeOnly = false) {
  return http.get<AgentConfigOut[]>('/agent-configs', { params: { active_only: activeOnly } })
}

export function getAgentConfig(id: number) {
  return http.get<AgentConfigOut>(`/agent-configs/${id}`)
}

export function createAgentConfig(payload: AgentConfigPayload) {
  return http.post<AgentConfigOut>('/agent-configs', payload)
}

export function updateAgentConfig(id: number, payload: Partial<AgentConfigPayload>) {
  return http.put<AgentConfigOut>(`/agent-configs/${id}`, payload)
}

export function deleteAgentConfig(id: number) {
  return http.delete<{ message: string }>(`/agent-configs/${id}`)
}

export function setDefaultAgentConfig(id: number) {
  return http.post<AgentConfigOut>(`/agent-configs/${id}/set-default`)
}

export function getAgentIntroduction() {
  return http.get<AgentConfigOut>('/agents/introduction')
}
