<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { VideoPlay, Refresh } from '@element-plus/icons-vue'
import TaskTimeline from '@/components/TaskTimeline.vue'
import StatusTag from '@/components/StatusTag.vue'
import ConfidenceBar from '@/components/ConfidenceBar.vue'
import { useBuildTaskStore } from '@/stores/buildTask'
import { useDocumentStore } from '@/stores/document'
import { useConfigStore } from '@/stores/config'
import { useAuthStore } from '@/stores/auth'
import * as agentApi from '@/api/agentConfig'
import * as buildApi from '@/api/build'
import { createTaskStream, type TaskEventPayload } from '@/utils/taskStream'
import { formatDate, relativeTime } from '@/utils/format'
import { SCHEMA_MODE_LABEL } from '@/utils/constants'
import { BUILD_OPTION_KEYS, buildOptionPayload, normalizeProgress } from '@/utils/buildTask'
import type { AgentConfigOut } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))

const docStore = useDocumentStore()
const buildStore = useBuildTaskStore()
const configStore = useConfigStore()
const auth = useAuthStore()

const selectedDocs = ref<number[]>([])
const modelConfigId = ref<number | null>(null)
const embeddingConfigId = ref<number | null>(null)
const agentConfigId = ref<number | null>(null)
const agentConfigs = ref<AgentConfigOut[]>([])
const schemaMode = ref('strict')
const optionKeys = BUILD_OPTION_KEYS
const options = ref<string[]>([...optionKeys])
// 高置信度自动通过阈值，0=关闭
const autoApproveThreshold = ref(0.85)

const starting = ref(false)
let stream: { close: () => void } | null = null

// 进度/批量事件不需要每次都 refresh task；只在 stage 切换或状态变化时刷新
const PROGRESS_EVENT_TYPES = new Set([
  'embedding_batch_done',
  'llm_batch_done',
  'chunk_extracted',
])
let lastRefreshAt = 0
let lastStatus = ''

const steps = [
  { key: 'select', label: '选择资料' },
  { key: 'config', label: '构建设置' },
  { key: 'running', label: '运行中' },
  { key: 'review', label: '等待审核' },
]

const activeStep = computed(() => {
  const s = buildStore.currentTask?.status
  if (!s) return '0'
  if (s === 'pending' || s === 'running') return '2'
  if (s === 'waiting_review' || s === 'completed') return '3'
  return '0'
})

const progressPercent = computed(() => {
  return normalizeProgress(buildStore.currentTask?.progress)
})

onMounted(async () => {
  const [, , loadedAgents] = await Promise.all([
    docStore.fetchDocuments(courseId.value),
    configStore.fetchAll(),
    agentApi.listAgentConfigs(true, 'build'),
  ])
  agentConfigs.value = loadedAgents
  const chat = configStore.configs.find((c) => c.capability === 'chat' && c.is_default)
  const embed = configStore.configs.find((c) => c.capability === 'embedding' && c.is_default)
  modelConfigId.value = chat?.id ?? configStore.configs.find((c) => c.capability === 'chat')?.id ?? null
  embeddingConfigId.value = embed?.id ?? configStore.configs.find((c) => c.capability === 'embedding')?.id ?? null
  agentConfigId.value = agentConfigs.value.find((c) => c.is_default)?.id ?? agentConfigs.value[0]?.id ?? null
  // 加载该课程最近的 build task，恢复状态（防止刷新页面后丢失）
  try {
    const latest = await buildApi.getLatestBuildTask(courseId.value)
    if (latest) {
      buildStore.currentTask = latest
      await buildStore.fetchEvents(latest.id, 0)
      // 如果后端服务重启后状态变 pending/服务重启消息，提示用户重新启动
      // 如果仍是 running，重新接 SSE
      if (latest.status === 'running') {
        await runStream(latest.id)
      } else if (latest.status === 'pending' && latest.error_message && latest.error_message.includes('重启')) {
        ElMessage.warning('检测到上次构建因服务重启中断，可重新启动')
      }
    }
  } catch (e) {
    // 拉取失败不阻塞 UI
    console.warn('load latest build task failed', e)
  }
})

onBeforeUnmount(() => stream?.close())

async function startBuild() {
  if (!selectedDocs.value.length) {
    ElMessage.warning('请至少选择一个文档')
    return
  }
  starting.value = true
  try {
    const buildOptions = { ...buildOptionPayload(options.value), auto_approve_threshold: autoApproveThreshold.value }
    const task = await buildStore.create({
      course_id: courseId.value,
      document_ids: selectedDocs.value,
      model_config_id: modelConfigId.value,
      embedding_config_id: embeddingConfigId.value,
      agent_config_id: agentConfigId.value,
      schema_mode: schemaMode.value,
      build_options: buildOptions,
    })
    await runStream(task.id)
  } finally {
    starting.value = false
  }
}

async function reconnect() {
  if (!buildStore.currentTask) return
  await buildStore.fetchEvents(buildStore.currentTask.id, 0)
  await runStream(buildStore.currentTask.id)
}

// 只展示最近 50 条事件，避免 el-table 渲染几百行导致卡顿
// 完整事件流仍可从「事件时间线」看，并保留所有关键节点（_started/_done/_failed）
const recentEvents = computed(() => {
  const list = buildStore.events
  if (list.length <= 50) return list.slice().reverse()
  // 优先保留非 _batch_done 事件，再补最近的 _batch_done
  const important: typeof list = []
  const batches: typeof list = []
  for (let i = list.length - 1; i >= 0 && important.length + batches.length < 50; i--) {
    const ev = list[i]
    if (ev.event_type.endsWith('_batch_done') || ev.event_type === 'llm_extraction' || ev.event_type === 'llm_relation_analysis') {
      batches.unshift(ev)
    } else {
      important.unshift(ev)
    }
  }
  // 把 batches 插到 important 前面（保持时间倒序）
  return [...batches.reverse(), ...important]
})

async function runStream(taskId: number) {
  stream?.close()
  await buildStore.refresh(taskId)
  await buildStore.fetchEvents(taskId, 0)
  lastStatus = buildStore.currentTask?.status ?? ''
  lastRefreshAt = Date.now()
  const lastEventId = buildStore.events.reduce((latest, event) => Math.max(latest, event.id), 0)

  const apiBase = import.meta.env.VITE_API_BASE || window.location.origin
  buildStore.streamStatus = 'connecting'
  stream = createTaskStream({
    taskId,
    token: auth.token,
    baseUrl: apiBase,
    lastEventId,
    onEvent(event: TaskEventPayload) {
      buildStore.appendEvent({
        id: event.id,
        task_id: taskId,
        event_type: event.event_type,
        stage: event.stage ?? null,
        message: event.message,
        payload_json: event.payload_json ?? '{}',
        created_at: event.created_at,
      })
      // 只在 stage 切换、状态变化、或超过 3 秒未刷新时才拉取任务状态
      // 避免每条 batch 事件都触发一次 HTTP 请求
      const isProgress = PROGRESS_EVENT_TYPES.has(event.event_type)
      const now = Date.now()
      const shouldRefresh =
        !isProgress ||
        now - lastRefreshAt > 3000
      if (shouldRefresh) {
        lastRefreshAt = now
        buildStore.refresh(taskId).then(() => {
          const newStatus = buildStore.currentTask?.status ?? ''
          if (newStatus !== lastStatus) {
            lastStatus = newStatus
          }
        }).catch(() => undefined)
      }
    },
    onError() {
      buildStore.streamStatus = 'error'
    },
    onClose() {
      buildStore.streamStatus = 'closed'
    },
  })
  buildStore.streamStatus = 'open'
}

async function cancel() {
  if (!buildStore.currentTask) return
  await import('@/api/build').then(({ cancelBuildTask }) =>
    cancelBuildTask(buildStore.currentTask!.id),
  )
  await buildStore.refresh(buildStore.currentTask.id)
  ElMessage.info('任务已取消')
}
</script>

<template>
  <div class="build-page">
    <section class="section">
      <div class="section__title">
        <div>
          <span>构建任务</span>
          <span class="help-text">配置选项后启动构建，任务进度通过 SSE 实时推送</span>
        </div>
        <StatusTag v-if="buildStore.currentTask" :status="buildStore.currentTask.status" />
      </div>
      <el-steps :active="Number(activeStep)" finish-status="success" align-center>
        <el-step v-for="s in steps" :key="s.key" :title="s.label" />
      </el-steps>
    </section>

    <div class="build-grid">
      <section class="section">
        <div class="section__title">选择文档</div>
        <el-checkbox-group v-model="selectedDocs" class="build-docs">
          <el-checkbox v-for="d in docStore.documents" :key="d.id" :value="d.id">
            <div class="build-docs__item">
              <span>{{ d.file_name }}</span>
              <span class="muted">{{ d.chunk_count }} chunks</span>
            </div>
          </el-checkbox>
        </el-checkbox-group>
        <el-empty v-if="!docStore.documents.length" description="请先在「文档」页上传文件" />
      </section>

      <section class="section">
        <div class="section__title">构建设置</div>
        <el-form label-width="120px">
          <el-form-item label="Chat Model">
            <el-select v-model="modelConfigId" placeholder="选择对话模型" style="width: 100%">
              <el-option
                v-for="c in configStore.configs.filter((c) => c.capability === 'chat')"
                :key="c.id"
                :value="c.id"
                :label="`${c.provider} · ${c.model_name}`"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="Embedding">
            <el-select v-model="embeddingConfigId" placeholder="选择 Embedding" style="width: 100%">
              <el-option
                v-for="c in configStore.configs.filter((c) => c.capability === 'embedding')"
                :key="c.id"
                :value="c.id"
                :label="`${c.provider} · ${c.model_name}`"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="智能体配置">
            <el-select v-model="agentConfigId" placeholder="选择智能体" style="width: 100%">
              <el-option v-for="agent in agentConfigs" :key="agent.id" :value="agent.id" :label="`${agent.name} · ${agent.version}`" />
            </el-select>
          </el-form-item>
          <el-form-item label="Schema 模式">
            <el-radio-group v-model="schemaMode">
              <el-radio-button v-for="(label, key) in SCHEMA_MODE_LABEL" :key="key" :value="key">
                {{ label }}
              </el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="构建选项">
            <el-checkbox-group v-model="options">
              <el-checkbox value="chapter">章节识别</el-checkbox>
              <el-checkbox value="extract">知识点抽取</el-checkbox>
              <el-checkbox value="relation">关系构建</el-checkbox>
              <el-checkbox value="dedup">去重</el-checkbox>
              <el-checkbox value="quality">质量检测</el-checkbox>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item label="自动审批阈值">
            <div class="threshold-row">
              <el-slider
                v-model="autoApproveThreshold"
                :min="0"
                :max="1"
                :step="0.05"
                :format-tooltip="(v: number) => v === 0 ? '关闭' : `≥ ${(v * 100).toFixed(0)}% 自动通过`"
                style="flex: 1; max-width: 360px"
              />
              <span class="threshold-value">
                <template v-if="autoApproveThreshold === 0">关闭</template>
                <template v-else>≥ {{ (autoApproveThreshold * 100).toFixed(0) }}% 自动通过</template>
              </span>
              <span class="threshold-hint">低于阈值留待人工复核</span>
            </div>
          </el-form-item>
        </el-form>
        <div class="build-actions">
          <el-button
            type="primary"
            :icon="VideoPlay"
            :loading="starting"
            @click="startBuild"
          >
            启动构建
          </el-button>
          <el-button :icon="Refresh" @click="reconnect" :disabled="!buildStore.currentTask">
            重新连接事件流
          </el-button>
          <el-button v-if="buildStore.currentTask?.status === 'running'" @click="cancel">
            取消任务
          </el-button>
        </div>
      </section>
    </div>

    <section v-if="buildStore.currentTask" class="section">
      <div class="section__title">
        <div>
          <span>任务进度</span>
          <span class="help-text">实时事件流</span>
        </div>
        <div class="task-meta">
          <StatusTag :status="buildStore.currentTask.status" />
          <span class="task-meta__code">任务号 {{ buildStore.currentTask.task_code }}</span>
          <span class="muted">开始于 {{ formatDate(buildStore.currentTask.started_at) }}</span>
          <span class="muted">更新 {{ relativeTime(buildStore.currentTask.updated_at) }}</span>
        </div>
      </div>
      <div class="progress-block">
        <div class="progress-block__header">
          <span class="progress-block__label">整体进度</span>
          <span class="progress-block__value numeric">{{ progressPercent }}%</span>
        </div>
        <el-progress
          :percentage="progressPercent"
          :stroke-width="10"
          :show-text="false"
          :status="buildStore.currentTask.status === 'failed' ? 'exception' : ''"
        />
      </div>
      <el-alert
        v-if="buildStore.currentTask.status === 'failed'"
        type="error"
        show-icon
        :title="`任务失败：${buildStore.currentTask.failed_stage || ''}`"
        :closable="false"
        class="error-alert"
      >
        <pre class="error-msg">{{ buildStore.currentTask.error_message }}</pre>
      </el-alert>
      <TaskTimeline :events="buildStore.events" />

      <el-table :data="recentEvents" stripe class="event-table" :max-height="400">
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatDate(row.created_at, false) }}</template>
        </el-table-column>
        <el-table-column prop="event_type" label="事件" width="140" />
        <el-table-column prop="stage" label="阶段" width="120" />
        <el-table-column prop="message" label="描述" />
      </el-table>
    </section>

    <section v-else class="section">
      <div class="empty-task">
        <el-empty description="尚未启动构建任务" :image-size="80">
          <template #image>
            <div class="empty-task__icon">
              <el-icon :size="40"><VideoPlay /></el-icon>
            </div>
          </template>
          <div class="empty-task__hint">
            选择文档与模型后，点击「启动构建」开始任务。任务进度会通过 SSE 实时推送，下方会显示事件时间线。
          </div>
        </el-empty>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;

.threshold-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;

  .threshold-value {
    font-weight: 600;
    color: $color-primary;
    white-space: nowrap;
    min-width: 130px;
  }
  .threshold-hint {
    font-size: $font-size-help;
    color: $color-text-secondary;
  }
}


.build-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.build-docs {
  display: flex;
  flex-direction: column;
  gap: 8px;

  &__item {
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }
}

.build-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.task-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: $font-size-help;
  color: $color-text-secondary;
  flex-wrap: wrap;

  &__code {
    font-family: $font-family-mono;
    color: $color-text-primary;
    font-weight: 500;
  }
}

.progress-block {
  background: $color-bg-soft;
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
  padding: 14px 16px;
  margin-bottom: 16px;

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }

  &__label {
    font-size: $font-size-help;
    color: $color-text-secondary;
  }

  &__value {
    font-size: 16px;
    font-weight: 600;
    color: $color-primary;
  }
}

.error-alert {
  margin-bottom: 16px;
}

.error-msg {
  margin: 6px 0 0;
  white-space: pre-wrap;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: $color-danger;
}

.event-table {
  margin-top: 12px;
}

.empty-task {
  padding: 8px 0;
  &__icon {
    width: 80px;
    height: 80px;
    border-radius: 50%;
    background: $color-primary-soft;
    color: $color-primary;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: 0 auto;
  }
  &__hint {
    color: $color-text-secondary;
    font-size: $font-size-body;
    max-width: 480px;
    margin: 12px auto 0;
    line-height: 1.7;
  }
}
</style>
