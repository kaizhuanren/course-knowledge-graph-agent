<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ChatDotRound, EditPen, MagicStick, View } from '@element-plus/icons-vue'
import * as agentApi from '@/api/agentConfig'
import type { AgentConfigOut } from '@/types/api'

const configs = ref<AgentConfigOut[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const previewVisible = ref(false)
const editing = ref<AgentConfigOut | null>(null)
const preview = ref<AgentConfigOut | null>(null)
const saving = ref(false)
const form = reactive({ system_prompt: '', prompt_template: '' })

const typeMeta: Record<AgentConfigOut['agent_type'], {
  label: string
  caption: string
  tagType: 'primary' | 'success' | 'warning'
  steps: string[]
}> = {
  build: {
    label: '构建智能体',
    caption: '资料 → 结构化图谱',
    tagType: 'primary',
    steps: ['解析资料', '抽取实体', '建立关系', '质量校验'],
  },
  chat: {
    label: '对话智能体',
    caption: '问题 → 证据化回答',
    tagType: 'success',
    steps: ['理解问题', '检索资料', '组织证据', '生成回答'],
  },
  governance: {
    label: '图谱治理智能体',
    caption: '问题 → 自动迭代修复',
    tagType: 'warning',
    steps: ['扫描问题', '制定策略', '执行修复', '复检收敛'],
  },
}

const governanceAgent = computed(() => configs.value.find((item) => item.agent_type === 'governance'))

async function refresh() {
  loading.value = true
  try {
    configs.value = await agentApi.listAgentConfigs()
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

function startEdit(row: AgentConfigOut) {
  editing.value = row
  form.system_prompt = row.system_prompt
  form.prompt_template = row.prompt_template
  dialogVisible.value = true
}

async function save() {
  if (!editing.value) return
  if (!form.system_prompt.trim() || !form.prompt_template.trim()) {
    ElMessage.warning('System Prompt 和 Prompt 模板不能为空')
    return
  }
  saving.value = true
  try {
    await agentApi.updateAgentConfig(editing.value.id, {
      system_prompt: form.system_prompt.trim(),
      prompt_template: form.prompt_template.trim(),
    })
    ElMessage.success(`${editing.value.name} 的 Prompt 已保存`)
    dialogVisible.value = false
    await refresh()
  } finally {
    saving.value = false
  }
}

function showPreview(row: AgentConfigOut) {
  preview.value = row
  previewVisible.value = true
}

function optionLabel(key: string) {
  const labels: Record<string, string> = {
    chapter_confidence: '章节置信度',
    fallback_chapter_confidence: '章节回退置信度',
    knowledge_point_confidence: '知识点置信度',
    relation_confidence: '关系置信度',
    sequence_relation_confidence: '顺序关系置信度',
    low_confidence_threshold: '低置信度阈值',
    llm_concurrency: 'LLM 并发数',
    top_k: '检索 Top K',
    cite_evidence: '引用证据',
    max_context_chunks: '最大上下文片段',
    temperature: '温度',
    target_issue_count: '目标问题数',
    max_repair_rounds: '最大修复轮次',
    repair_concurrency: '修复并发数',
    duplicate_threshold: '重复判定阈值',
    require_evidence: '要求关系证据',
  }
  return labels[key] || key
}

function optionValue(value: unknown) {
  if (typeof value === 'boolean') return value ? '是' : '否'
  return String(value)
}
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div>
        <div class="page__title">智能体管理</div>
        <div class="page__subtitle">统一管理构建、对话与图谱治理智能体；管理员仅可调整运行 Prompt</div>
      </div>
      <div class="policy-note"><el-icon><MagicStick /></el-icon>介绍、能力、版本和参数由系统维护</div>
    </header>

    <section class="agent-summary">
      <div>
        <span class="agent-summary__number">{{ configs.length }}</span>
        <span>个持久化智能体</span>
      </div>
      <div class="summary-divider" />
      <div>
        <span class="status-dot" />
        <span>{{ configs.filter((item) => item.is_active).length }} 个运行中</span>
      </div>
      <div class="summary-divider" />
      <div>
        <span>角色隔离</span>
        <strong>构建 · 对话 · 治理</strong>
      </div>
    </section>

    <section class="section" v-loading="loading">
      <div class="agent-grid">
        <article
          v-for="config in configs"
          :key="config.id"
          class="agent-card"
          :class="`agent-card--${config.agent_type}`"
        >
          <header class="agent-card__head">
            <el-tag :type="typeMeta[config.agent_type].tagType" effect="light">
              {{ typeMeta[config.agent_type].label }}
            </el-tag>
            <span class="version">{{ config.version }}</span>
          </header>
          <div class="agent-icon">
            <el-icon v-if="config.agent_type === 'chat'"><ChatDotRound /></el-icon>
            <el-icon v-else><MagicStick /></el-icon>
          </div>
          <h3>{{ config.name }}</h3>
          <div class="agent-card__code">{{ config.code }}</div>
          <p>{{ config.description }}</p>
          <div class="capabilities">
            <el-tag v-for="item in config.capabilities" :key="item" size="small" effect="plain">{{ item }}</el-tag>
          </div>
          <div class="flow-line">
            <template v-for="(step, index) in typeMeta[config.agent_type].steps" :key="step">
              <span>{{ step }}</span><i v-if="index < typeMeta[config.agent_type].steps.length - 1">→</i>
            </template>
          </div>
          <footer>
            <span>已调用 {{ config.usage_count }} 次</span>
            <div>
              <el-button link :icon="View" @click="showPreview(config)">预览</el-button>
              <el-button link type="primary" :icon="EditPen" @click="startEdit(config)">编辑 Prompt</el-button>
            </div>
          </footer>
        </article>
      </div>
      <el-empty v-if="!loading && !configs.length" description="暂无智能体配置" />
    </section>

    <section v-if="governanceAgent" class="governance-preview">
      <div>
        <div class="governance-preview__eyebrow">GRAPH GOVERNANCE AGENT</div>
        <h2>图谱治理智能体预览</h2>
        <p>以“扫描—修复—复检”为闭环，持续处理重复、孤立、环路、证据缺失和低置信问题。</p>
      </div>
      <div class="governance-loop">
        <div><b>01</b><span>问题扫描</span></div>
        <i>→</i>
        <div><b>02</b><span>并发修复</span></div>
        <i>→</i>
        <div><b>03</b><span>质量复检</span></div>
        <i>↻</i>
        <div class="target"><b>&lt; 10</b><span>问题目标</span></div>
      </div>
      <el-button type="warning" plain :icon="View" @click="showPreview(governanceAgent)">查看治理配置</el-button>
    </section>

    <el-dialog v-model="dialogVisible" title="编辑智能体 Prompt" width="820px">
      <div v-if="editing" class="edit-identity">
        <div>
          <el-tag :type="typeMeta[editing.agent_type].tagType">{{ typeMeta[editing.agent_type].label }}</el-tag>
          <strong>{{ editing.name }}</strong>
        </div>
        <span>{{ editing.code }} · {{ editing.version }}</span>
      </div>
      <el-alert
        title="管理员仅可编辑 Prompt。介绍、能力、版本和构建参数由系统维护并持久化。"
        type="info"
        :closable="false"
        show-icon
      />
      <el-form label-position="top" class="prompt-form">
        <el-form-item label="System Prompt" required>
          <el-input v-model="form.system_prompt" type="textarea" :rows="8" resize="vertical" />
        </el-form-item>
        <el-form-item label="Prompt 模板" required>
          <el-input v-model="form.prompt_template" type="textarea" :rows="8" resize="vertical" />
          <div class="field-help">保留模板中的双花括号变量，运行时会自动注入课程、资料或治理请求。</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存 Prompt</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="智能体运行预览" width="820px">
      <template v-if="preview">
        <div class="preview-head">
          <div>
            <el-tag :type="typeMeta[preview.agent_type].tagType">{{ typeMeta[preview.agent_type].label }}</el-tag>
            <h2>{{ preview.name }}</h2>
            <p>{{ preview.description }}</p>
          </div>
          <div class="preview-version"><span>VERSION</span><strong>{{ preview.version }}</strong></div>
        </div>
        <h4>运行流程</h4>
        <div class="preview-flow">
          <template v-for="(step, index) in typeMeta[preview.agent_type].steps" :key="step">
            <div><b>{{ String(index + 1).padStart(2, '0') }}</b><span>{{ step }}</span></div>
            <i v-if="index < typeMeta[preview.agent_type].steps.length - 1">→</i>
          </template>
        </div>
        <div class="preview-columns">
          <section>
            <h4>能力</h4>
            <div class="capabilities"><el-tag v-for="item in preview.capabilities" :key="item">{{ item }}</el-tag></div>
          </section>
          <section>
            <h4>构建 / 运行参数</h4>
            <dl class="options">
              <template v-for="(value, key) in preview.options" :key="key">
                <dt>{{ optionLabel(String(key)) }}</dt><dd>{{ optionValue(value) }}</dd>
              </template>
            </dl>
          </section>
        </div>
        <h4>System Prompt</h4>
        <pre>{{ preview.system_prompt }}</pre>
        <h4>Prompt 模板</h4>
        <pre>{{ preview.prompt_template }}</pre>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use '../styles/variables.scss' as *;

.policy-note { display: flex; align-items: center; gap: 8px; padding: 9px 13px; border: 1px solid $color-border-light; border-radius: $radius-md; color: $color-text-secondary; background: $color-bg-surface; font-size: 13px; }
.agent-summary { display: flex; align-items: center; gap: 22px; margin-bottom: 18px; padding: 14px 18px; border: 1px solid $color-border-light; border-radius: $radius-lg; background: $color-bg-surface; color: $color-text-secondary; font-size: 13px; }
.agent-summary > div { display: flex; align-items: baseline; gap: 8px; }
.agent-summary__number { color: $color-text-strong; font-size: 25px; font-weight: 700; }
.agent-summary strong { color: $color-text-strong; }
.summary-divider { width: 1px; height: 24px; background: $color-border-light; }
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: #22a06b; box-shadow: 0 0 0 4px rgba(34, 160, 107, .12); }
.agent-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.agent-card { position: relative; overflow: hidden; border: 1px solid $color-border-light; border-radius: $radius-lg; padding: 18px; background: $color-bg-surface; }
.agent-card::before { content: ''; position: absolute; inset: 0 0 auto; height: 3px; background: #3b82f6; }
.agent-card--chat::before { background: #22a06b; }
.agent-card--governance::before { background: #d97706; }
.agent-card__head, .agent-card footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.version { color: $color-text-secondary; font-family: $font-family-mono; font-size: 12px; }
.agent-icon { display: grid; place-items: center; width: 40px; height: 40px; margin-top: 18px; border-radius: 12px; background: $color-bg-soft; color: $color-primary; font-size: 20px; }
.agent-card--chat .agent-icon { color: #16875d; }
.agent-card--governance .agent-icon { color: #b45309; }
.agent-card h3 { margin: 12px 0 3px; color: $color-text-strong; }
.agent-card__code { font-family: $font-family-mono; color: $color-text-secondary; font-size: 12px; }
.agent-card p { min-height: 66px; color: $color-text-regular; line-height: 1.65; }
.capabilities { display: flex; flex-wrap: wrap; gap: 6px; }
.flow-line { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 16px; padding: 10px; border-radius: $radius-md; background: $color-bg-soft; color: $color-text-secondary; font-size: 11px; }
.flow-line i { font-style: normal; opacity: .55; }
.agent-card footer { margin-top: 14px; padding-top: 12px; border-top: 1px solid $color-border-light; color: $color-text-secondary; font-size: 12px; }
.governance-preview { display: grid; grid-template-columns: 1.2fr 2fr auto; align-items: center; gap: 28px; margin-top: 18px; padding: 24px; border: 1px solid rgba(217, 119, 6, .25); border-radius: $radius-lg; background: linear-gradient(135deg, rgba(217, 119, 6, .08), $color-bg-surface 54%); }
.governance-preview__eyebrow { color: #b45309; font-family: $font-family-mono; font-size: 11px; letter-spacing: .12em; }
.governance-preview h2 { margin: 7px 0; }
.governance-preview p { margin: 0; color: $color-text-secondary; line-height: 1.6; }
.governance-loop { display: flex; align-items: center; justify-content: center; gap: 9px; }
.governance-loop div { display: flex; flex-direction: column; gap: 4px; min-width: 72px; padding: 10px; border-radius: $radius-md; background: $color-bg-surface; text-align: center; box-shadow: 0 4px 14px rgba(30, 41, 59, .06); }
.governance-loop b { color: #b45309; }
.governance-loop span { color: $color-text-secondary; font-size: 11px; }
.governance-loop i { color: #d97706; font-style: normal; }
.governance-loop .target { background: #fff7ed; }
.edit-identity { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; color: $color-text-secondary; font-size: 12px; }
.edit-identity div { display: flex; align-items: center; gap: 10px; }
.edit-identity strong { color: $color-text-strong; font-size: 16px; }
.prompt-form { margin-top: 18px; }
.field-help { margin-top: 6px; color: $color-text-secondary; font-size: 12px; }
.preview-head { display: flex; justify-content: space-between; gap: 30px; }
.preview-head h2 { margin: 10px 0 6px; }
.preview-head p { max-width: 600px; margin: 0; color: $color-text-secondary; line-height: 1.7; }
.preview-version { display: flex; flex-direction: column; align-items: flex-end; color: $color-text-secondary; font-size: 10px; letter-spacing: .1em; }
.preview-version strong { margin-top: 5px; color: $color-text-strong; font-size: 16px; letter-spacing: 0; }
.preview-flow { display: flex; align-items: center; gap: 9px; }
.preview-flow div { display: flex; align-items: center; gap: 7px; flex: 1; padding: 10px; border: 1px solid $color-border-light; border-radius: $radius-md; }
.preview-flow b { color: $color-primary; font-family: $font-family-mono; }
.preview-flow i { color: $color-text-secondary; font-style: normal; }
.preview-columns { display: grid; grid-template-columns: 1fr 1.2fr; gap: 24px; margin-top: 18px; }
.options { display: grid; grid-template-columns: 1fr auto; gap: 8px 16px; margin: 0; font-size: 13px; }
.options dt { color: $color-text-secondary; }
.options dd { margin: 0; color: $color-text-strong; font-family: $font-family-mono; }
h4 { margin: 20px 0 10px; color: $color-text-strong; }
pre { max-height: 240px; overflow: auto; white-space: pre-wrap; padding: 13px; border: 1px solid $color-border-light; background: $color-bg-soft; border-radius: $radius-md; line-height: 1.6; }

@media (max-width: 1100px) {
  .agent-grid { grid-template-columns: 1fr; }
  .governance-preview { grid-template-columns: 1fr; }
}
</style>
