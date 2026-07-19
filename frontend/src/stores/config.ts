import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as configApi from '@/api/llmConfig'
import type { LLMConfigOut } from '@/types/api'

export const useConfigStore = defineStore('config', () => {
  const configs = ref<LLMConfigOut[]>([])
  const loading = ref(false)

  async function fetchAll(capability?: string) {
    loading.value = true
    try {
      configs.value = await configApi.listLLMConfigs(capability)
    } finally {
      loading.value = false
    }
    return configs.value
  }

  async function create(payload: configApi.LLMConfigPayload) {
    const item = await configApi.createLLMConfig(payload)
    configs.value.unshift(item)
    return item
  }

  async function update(id: number, payload: Partial<configApi.LLMConfigPayload>) {
    const item = await configApi.updateLLMConfig(id, payload)
    const idx = configs.value.findIndex((c) => c.id === id)
    if (idx > -1) configs.value[idx] = item
    return item
  }

  async function remove(id: number) {
    await configApi.deleteLLMConfig(id)
    configs.value = configs.value.filter((c) => c.id !== id)
  }

  async function setDefault(id: number) {
    const item = await configApi.setDefaultLLMConfig(id)
    configs.value = configs.value.map((c) => ({ ...c, is_default: c.id === id }))
    return item
  }

  async function test(id: number) {
    return configApi.testLLMConfig(id)
  }

  return { configs, loading, fetchAll, create, update, remove, setDefault, test }
})
