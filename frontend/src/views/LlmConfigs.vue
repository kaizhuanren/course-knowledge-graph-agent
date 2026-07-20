<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Star, StarFilled, Delete, EditPen, View } from '@element-plus/icons-vue'
import { useConfigStore } from '@/stores/config'
import { CAPABILITY_LABEL, STATUS_TAG_TYPE } from '@/utils/constants'
import type { LLMConfigOut } from '@/types/api'

const configStore = useConfigStore()

// 百炼（阿里云大模型服务平台，原 DashScope / 灵积）OpenAI 兼容端点
// 控制台已迁至 https://bailian.console.aliyun.com/，API 域名保持不变
// 国际版（新加坡）：https://dashscope-intl.aliyuncs.com/compatible-mode/v1
const BAILIAN_BASE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1'

const capability = ref<string>('')
const dialogVisible = ref(false)
const form = reactive({
  id: 0,
  provider: 'qwen',
  capability: 'chat',
  model_name: 'qwen3.7-plus',
  base_url: BAILIAN_BASE_URL,
  api_key: '',
  temperature: 0.2,
  max_tokens: 4096,
  is_default: false,
  is_active: true,
})

const DEFAULT_BASE_URLS: Record<string, string> = {
  qwen: BAILIAN_BASE_URL,
  openai: 'https://api.openai.com/v1',
  deepseek: 'https://api.deepseek.com/v1',
}

const DEFAULT_MODELS: Record<string, string> = {
  chat: 'qwen3.7-plus',
  embedding: 'qwen3.7-text-embedding',
  vision: 'qwen3-vl-flash',
}

const filteredConfigs = computed(() =>
  configStore.configs.filter((c) => !capability.value || c.capability === capability.value),
)

watch(
  () => form.capability,
  (value) => {
    const fallback = DEFAULT_MODELS[value] ?? 'qwen3.7-plus'
    const isKnownDefault = Object.values(DEFAULT_MODELS).includes(form.model_name)
    if (!form.id || isKnownDefault) {
      form.model_name = fallback
    }
  },
)

watch(
  () => form.provider,
  (value) => {
    if (!form.id) {
      const defaultUrl = DEFAULT_BASE_URLS[value] ?? ''
      if (defaultUrl) form.base_url = defaultUrl
    }
  },
)

onMounted(() => configStore.fetchAll())

function startCreate() {
  Object.assign(form, {
    id: 0,
    provider: 'qwen',
    capability: 'chat',
    model_name: 'qwen3.7-plus',
    base_url: BAILIAN_BASE_URL,
    api_key: '',
    temperature: 0.2,
    max_tokens: 4096,
    is_default: false,
    is_active: true,
  })
  dialogVisible.value = true
}

function startEdit(item: LLMConfigOut) {
  Object.assign(form, {
    id: item.id,
    provider: item.provider,
    capability: item.capability,
    model_name: item.model_name,
    base_url: item.base_url || '',
    api_key: '',
    temperature: item.temperature,
    max_tokens: item.max_tokens,
    is_default: item.is_default,
    is_active: item.is_active,
  })
  dialogVisible.value = true
}

async function save() {
  const payload = {
    provider: form.provider,
    capability: form.capability,
    model_name: form.model_name,
    base_url: form.base_url || undefined,
    api_key: form.api_key || undefined,
    temperature: form.temperature,
    max_tokens: form.max_tokens,
    is_default: form.is_default,
    is_active: form.is_active,
  }
  if (form.id) {
    await configStore.update(form.id, payload)
    ElMessage.success('已更新')
  } else {
    await configStore.create(payload)
    ElMessage.success('已创建')
  }
  dialogVisible.value = false
}

async function setDefault(item: LLMConfigOut) {
  await configStore.setDefault(item.id)
  ElMessage.success(`已将 ${item.model_name} 设为默认`)
}

async function test(item: LLMConfigOut) {
  const res = await configStore.test(item.id)
  ElMessageBox.alert(`${res.message}\nProvider: ${res.provider}\nModel: ${res.model_name}`, '连通性提示')
}

async function remove(item: LLMConfigOut) {
  await ElMessageBox.confirm(`确认删除 ${item.model_name}？`, '删除配置', { type: 'warning' })
  await configStore.remove(item.id)
  ElMessage.success('已删除')
}

function startEditRow(row: unknown) {
  startEdit(row as LLMConfigOut)
}

function setDefaultRow(row: unknown) {
  return setDefault(row as LLMConfigOut)
}

function testRow(row: unknown) {
  return test(row as LLMConfigOut)
}

function removeRow(row: unknown) {
  return remove(row as LLMConfigOut)
}
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div>
        <div class="page__title">模型配置</div>
        <div class="page__subtitle">管理对话（Chat）和嵌入（Embedding）模型，配置默认模型与连通性测试</div>
      </div>
      <div class="page__actions">
        <el-button type="primary" :icon="Plus" @click="startCreate">新增配置</el-button>
      </div>
    </header>

    <section class="section">
      <div class="filter-row">
        <el-radio-group v-model="capability">
          <el-radio-button value="">全部</el-radio-button>
          <el-radio-button value="chat">对话</el-radio-button>
          <el-radio-button value="embedding">嵌入</el-radio-button>
          <el-radio-button value="vision">视觉</el-radio-button>
        </el-radio-group>
      </div>

      <el-table :data="filteredConfigs" stripe v-loading="configStore.loading">
        <el-table-column prop="provider" label="Provider" width="120" />
        <el-table-column prop="model_name" label="模型" min-width="200" />
        <el-table-column label="能力" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ CAPABILITY_LABEL[row.capability] || row.capability }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="api_key_masked" label="API Key" width="200" />
        <el-table-column label="默认" width="80" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.is_default" :size="20" color="#ffb300"><StarFilled /></el-icon>
            <el-button v-else link :icon="Star" @click="setDefaultRow(row)" />
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? STATUS_TAG_TYPE.approved : STATUS_TAG_TYPE.rejected" size="small" effect="plain">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="testRow(row)">测试</el-button>
            <el-button link type="primary" :icon="EditPen" @click="startEditRow(row)">编辑</el-button>
            <el-button link type="danger" :icon="Delete" @click="removeRow(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!filteredConfigs.length" description="暂无配置" />
    </section>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑配置' : '新增配置'" width="520px">
      <el-form label-width="100px">
        <el-form-item label="能力">
          <el-radio-group v-model="form.capability">
            <el-radio-button value="chat">对话</el-radio-button>
            <el-radio-button value="embedding">嵌入</el-radio-button>
            <el-radio-button value="vision">视觉</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="Provider">
          <el-select v-model="form.provider" style="width: 100%">
          <el-option label="百炼 Qwen" value="qwen" />
          <el-option label="OpenAI" value="openai" />
          <el-option label="DeepSeek" value="deepseek" />

            <el-option label="Anthropic" value="anthropic" />
            <el-option label="Custom" value="custom" />
          </el-select>
        </el-form-item>
        <el-form-item label="模型名称">
          <el-input v-model="form.model_name" placeholder="如 qwen-plus, qwen3-max, text-embedding-v3" />
        </el-form-item>
        <el-form-item label="Base URL">
          <el-input v-model="form.base_url" placeholder="选择 Provider 后自动填入默认地址，可手动修改" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input v-model="form.api_key" type="password" show-password placeholder="仅写入时显示，已保存将脱敏" />
        </el-form-item>
        <el-form-item label="Temperature">
          <el-slider v-model="form.temperature" :min="0" :max="2" :step="0.05" />
        </el-form-item>
        <el-form-item label="Max Tokens">
          <el-input-number v-model="form.max_tokens" :min="1" :step="512" />
        </el-form-item>
        <el-form-item label="默认">
          <el-switch v-model="form.is_default" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.filter-row {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}
</style>
