<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, EditPen, View, Delete, Star } from '@element-plus/icons-vue'
import * as agentApi from '@/api/agentConfig'
import type { AgentConfigOut, AgentConfigPayload } from '@/types/api'

const configs = ref<AgentConfigOut[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const previewVisible = ref(false)
const editingId = ref(0)
const preview = ref<AgentConfigOut | null>(null)
const form = reactive({
  code: '',
  name: '',
  description: '',
  version: 'v1.0.0',
  system_prompt: '',
  prompt_template: '',
  capabilities: '',
  chapter_confidence: 0.75,
  knowledge_point_confidence: 0.68,
  relation_confidence: 0.8,
  low_confidence_threshold: 0.6,
  is_default: false,
  is_active: true,
})

async function refresh() {
  loading.value = true
  try {
    configs.value = await agentApi.listAgentConfigs()
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

function resetForm() {
  Object.assign(form, {
    code: '', name: '', description: '', version: 'v1.0.0', system_prompt: '', prompt_template: '', capabilities: '',
    chapter_confidence: 0.75, knowledge_point_confidence: 0.68, relation_confidence: 0.8, low_confidence_threshold: 0.6,
    is_default: false, is_active: true,
  })
  editingId.value = 0
}

function startCreate() {
  resetForm()
  dialogVisible.value = true
}

function startEdit(row: AgentConfigOut) {
  editingId.value = row.id
  Object.assign(form, {
    code: row.code,
    name: row.name,
    description: row.description,
    version: row.version,
    system_prompt: row.system_prompt,
    prompt_template: row.prompt_template,
    capabilities: row.capabilities.join('，'),
    chapter_confidence: Number(row.options.chapter_confidence ?? 0.75),
    knowledge_point_confidence: Number(row.options.knowledge_point_confidence ?? 0.68),
    relation_confidence: Number(row.options.relation_confidence ?? 0.8),
    low_confidence_threshold: Number(row.options.low_confidence_threshold ?? 0.6),
    is_default: row.is_default,
    is_active: row.is_active,
  })
  dialogVisible.value = true
}

function payload(): AgentConfigPayload {
  return {
    code: form.code,
    name: form.name,
    description: form.description,
    version: form.version,
    system_prompt: form.system_prompt,
    prompt_template: form.prompt_template,
    capabilities: form.capabilities.split(/[，,]/).map((item) => item.trim()).filter(Boolean),
    options: {
      chapter_confidence: form.chapter_confidence,
      fallback_chapter_confidence: 0.5,
      knowledge_point_confidence: form.knowledge_point_confidence,
      relation_confidence: form.relation_confidence,
      sequence_relation_confidence: 0.55,
      low_confidence_threshold: form.low_confidence_threshold,
    },
    is_default: form.is_default,
    is_active: form.is_active,
  }
}

async function save() {
  if (!form.code || !form.name || !form.description) {
    ElMessage.warning('请填写代码、名称和介绍')
    return
  }
  if (editingId.value) await agentApi.updateAgentConfig(editingId.value, payload())
  else await agentApi.createAgentConfig(payload())
  ElMessage.success('智能体配置已保存')
  dialogVisible.value = false
  await refresh()
}

async function remove(row: AgentConfigOut) {
  await ElMessageBox.confirm(`确认删除「${row.name}」？`, '删除配置', { type: 'warning' })
  await agentApi.deleteAgentConfig(row.id)
  ElMessage.success('配置已删除')
  await refresh()
}

async function setDefault(row: AgentConfigOut) {
  await agentApi.setDefaultAgentConfig(row.id)
  ElMessage.success(`已将 ${row.name} 设为默认智能体`)
  await refresh()
}

function showPreview(row: AgentConfigOut) {
  preview.value = row
  previewVisible.value = true
}
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div><div class="page__title">智能体管理</div><div class="page__subtitle">持久化管理智能体介绍、能力、Prompt、版本和构建参数</div></div>
      <el-button type="primary" :icon="Plus" @click="startCreate">新增智能体</el-button>
    </header>

    <section class="section" v-loading="loading">
      <div class="agent-grid">
        <article v-for="config in configs" :key="config.id" class="agent-card">
          <header class="agent-card__head">
            <div><el-tag v-if="config.is_default" type="success" size="small">默认</el-tag><el-tag v-if="!config.is_active" type="info" size="small">已停用</el-tag></div>
            <span>{{ config.version }}</span>
          </header>
          <h3>{{ config.name }}</h3>
          <div class="agent-card__code">{{ config.code }}</div>
          <p>{{ config.description }}</p>
          <div class="capabilities"><el-tag v-for="item in config.capabilities" :key="item" size="small" effect="plain">{{ item }}</el-tag></div>
          <footer><span>调用 {{ config.usage_count }} 次</span><div><el-button link :icon="View" @click="showPreview(config)">介绍</el-button><el-button link :icon="Star" @click="setDefault(config)">默认</el-button><el-button link :icon="EditPen" @click="startEdit(config)">编辑</el-button><el-button link type="danger" :icon="Delete" :disabled="config.is_default" @click="remove(config)">删除</el-button></div></footer>
        </article>
      </div>
      <el-empty v-if="!loading && !configs.length" description="暂无智能体配置" />
    </section>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑智能体' : '新增智能体'" width="760px">
      <el-form label-width="110px">
        <div class="form-grid">
          <el-form-item label="代码" required><el-input v-model="form.code" /></el-form-item>
          <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
          <el-form-item label="版本"><el-input v-model="form.version" /></el-form-item>
          <el-form-item label="能力"><el-input v-model="form.capabilities" placeholder="文档解析，知识点抽取，关系构建" /></el-form-item>
        </div>
        <el-form-item label="智能体介绍" required><el-input v-model="form.description" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="System Prompt"><el-input v-model="form.system_prompt" type="textarea" :rows="4" /></el-form-item>
        <el-form-item label="Prompt 模板"><el-input v-model="form.prompt_template" type="textarea" :rows="4" /></el-form-item>
        <div class="form-grid">
          <el-form-item label="章节置信度"><el-input-number v-model="form.chapter_confidence" :min="0" :max="1" :step="0.05" /></el-form-item>
          <el-form-item label="知识点置信度"><el-input-number v-model="form.knowledge_point_confidence" :min="0" :max="1" :step="0.05" /></el-form-item>
          <el-form-item label="关系置信度"><el-input-number v-model="form.relation_confidence" :min="0" :max="1" :step="0.05" /></el-form-item>
          <el-form-item label="低置信度阈值"><el-input-number v-model="form.low_confidence_threshold" :min="0" :max="1" :step="0.05" /></el-form-item>
        </div>
        <el-form-item label="状态"><el-switch v-model="form.is_active" active-text="启用" /><el-switch v-model="form.is_default" active-text="设为默认" style="margin-left: 24px" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialogVisible = false">取消</el-button><el-button type="primary" @click="save">保存</el-button></template>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="智能体介绍" width="680px">
      <template v-if="preview"><h2>{{ preview.name }} <small>{{ preview.version }}</small></h2><p class="intro">{{ preview.description }}</p><h4>能力</h4><div class="capabilities"><el-tag v-for="item in preview.capabilities" :key="item">{{ item }}</el-tag></div><h4>System Prompt</h4><pre>{{ preview.system_prompt }}</pre><h4>Prompt 模板</h4><pre>{{ preview.prompt_template }}</pre></template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use '../styles/variables.scss' as *;

.agent-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
.agent-card { border: 1px solid $color-border-light; border-radius: $radius-lg; padding: 18px; background: $color-bg-surface; }
.agent-card__head, .agent-card footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.agent-card h3 { margin: 14px 0 2px; color: $color-text-strong; }
.agent-card__code { font-family: $font-family-mono; color: $color-text-secondary; font-size: 12px; }
.agent-card p { min-height: 48px; color: $color-text-regular; line-height: 1.6; }
.agent-card footer { margin-top: 16px; color: $color-text-secondary; font-size: 12px; }
.capabilities { display: flex; flex-wrap: wrap; gap: 6px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.intro { line-height: 1.8; }
pre { white-space: pre-wrap; padding: 12px; background: $color-bg-soft; border-radius: $radius-md; }
small { color: $color-text-secondary; font-weight: 400; }
</style>
