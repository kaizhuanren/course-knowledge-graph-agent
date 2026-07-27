import { http } from './request'
import type { AgentConfigOut, AgentPromptPayload } from '@/types/api'

export function listAgentConfigs(activeOnly = false, agentType?: AgentConfigOut['agent_type']) {
  return http.get<AgentConfigOut[]>('/agent-configs', {
    params: { active_only: activeOnly, agent_type: agentType },
  })
}

export function getAgentConfig(id: number) {
  return http.get<AgentConfigOut>(`/agent-configs/${id}`)
}

export function updateAgentConfig(id: number, payload: AgentPromptPayload) {
  return http.put<AgentConfigOut>(`/agent-configs/${id}`, payload)
}

export function getAgentIntroduction() {
  return http.get<AgentConfigOut>('/agents/introduction')
}
