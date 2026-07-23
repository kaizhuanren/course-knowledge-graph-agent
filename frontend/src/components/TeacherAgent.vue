<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { Promotion, MagicStick } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import * as teacherAgentApi from '@/api/teacherAgent'

interface ToolLogEntry {
  name: string
  arguments: Record<string, any>
  result: { ok: boolean; data?: any; error?: string }
}

interface ChatTurn {
  role: 'user' | 'assistant' | 'system'
  content: string
  toolLog?: ToolLogEntry[]
  pending?: boolean
}

const props = defineProps<{
  courseId: number
  versionId?: number
}>()

const emit = defineEmits<{
  (e: 'graph-changed'): void
}>()

const turns = ref<ChatTurn[]>([
  {
    role: 'system',
    content: '智能调整助手已就绪。可以这样描述需求：\n• "把『缓存局部性』挂到『内存地址』所属章节，并和它建立 RELATED_TO 关系"\n• "搜索所有 pending 的知识点，列出名字"\n• "把 id=123 的知识点改名为 X，定义改为 Y"',
  },
])
const input = ref('')
const loading = ref(false)
const messagesRef = ref<HTMLElement | null>(null)
const expandedTools = ref<Set<number>>(new Set())

const history = computed(() =>
  turns.value
    .filter((t) => (t.role === 'user' || t.role === 'assistant') && t.content)
    .map((t) => ({ role: t.role, content: t.content })),
)

async function send() {
  const text = input.value.trim()
  if (!text || loading.value) return
  input.value = ''
  const userTurn: ChatTurn = { role: 'user', content: text }
  turns.value.push(userTurn)
  const assistantTurn: ChatTurn = {
    role: 'assistant',
    content: '',
    toolLog: [],
    pending: true,
  }
  turns.value.push(assistantTurn)
  await nextTick()
  scrollToBottom()
  loading.value = true
  try {
    const resp = await teacherAgentApi.adjust({
      course_id: props.courseId,
      version_id: props.versionId,
      message: text,
      history: history.value.slice(0, -1),
    })
    assistantTurn.content = resp.reply || '(已完成工具调用，无额外说明)'
    assistantTurn.toolLog = resp.tool_log || []
    assistantTurn.pending = false
    if (resp.tool_log?.some((t: ToolLogEntry) =>
      ['update_knowledge_point', 'set_knowledge_point_chapter',
       'create_relation', 'delete_relation',
       'approve_knowledge_point', 'reject_knowledge_point',
       'merge_knowledge_points',
       'create_chapter', 'update_chapter', 'merge_chapters',
       'delete_chapter', 'approve_chapter', 'reject_chapter',
       'auto_connect_isolated', 'auto_merge_duplicates',
       'backfill_relation_evidence'].includes(t.name))) {
      emit('graph-changed')
    }
  } catch (err: any) {
    assistantTurn.content = `请求失败：${err?.response?.data?.detail || err?.message || err}`
    assistantTurn.pending = false
    ElMessage.error('agent 调用失败')
  } finally {
    loading.value = false
    await nextTick()
    scrollToBottom()
  }
}

function scrollToBottom() {
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  }
}

function toggleTool(index: number) {
  if (expandedTools.value.has(index)) {
    expandedTools.value.delete(index)
  } else {
    expandedTools.value.add(index)
  }
}

function isToolExpanded(index: number) {
  return expandedTools.value.has(index)
}

function onKeydown(e: Event) {
  const ke = e as KeyboardEvent
  if (ke.key === 'Enter' && !ke.shiftKey) {
    ke.preventDefault()
    send()
  }
}

function toolSummary(tool: ToolLogEntry): string {
  const args = tool.arguments || {}
  switch (tool.name) {
    case 'search_knowledge_points':
      return `搜索 "${args.query}"`
    case 'get_knowledge_point':
      return `查看 KP #${args.kp_id}`
    case 'get_chapter':
      return `查看章节 #${args.chapter_id}`
    case 'list_chapters':
      return '列出所有章节'
    case 'find_related_points':
      return `查找 KP #${args.kp_id} 的关联`
    case 'update_knowledge_point':
      return `修改 KP #${args.kp_id}`
    case 'set_knowledge_point_chapter':
      return `把 KP #${args.kp_id} 移动到章节 #${args.chapter_id}`
    case 'create_relation':
      return `建立关系 ${args.source_id} → ${args.target_id} (${args.relation_type})`
    case 'delete_relation':
      return `删除关系 #${args.relation_id}`
    case 'approve_knowledge_point':
      return `通过 KP #${args.kp_id}`
    case 'reject_knowledge_point':
      return `驳回 KP #${args.kp_id}`
    case 'merge_knowledge_points':
      return `合并 KP #${args.keep_id} ← #${args.remove_id}`
    case 'create_chapter':
      return `新建章节「${args.title}」`
    case 'update_chapter':
      return `更新章节 #${args.chapter_id}`
    case 'merge_chapters':
      return `合并章节 #${args.keep_id} ← #${args.remove_id}`
    case 'delete_chapter':
      return `删除章节 #${args.chapter_id}`
    case 'approve_chapter':
      return `通过章节 #${args.chapter_id}`
    case 'reject_chapter':
      return `驳回章节 #${args.chapter_id}`
    case 'auto_connect_isolated':
      return `自动连接 ${args.limit || 50} 个孤立节点`
    case 'auto_merge_duplicates':
      return `自动合并重复 KP (阈值 ${args.threshold || 0.85})`
    case 'backfill_relation_evidence':
      return `补充 ${args.limit || 500} 个关系证据`
    default:
      return tool.name
  }
}
</script>

<template>
  <div class="teacher-agent">
    <div ref="messagesRef" class="agent-messages">
      <div v-for="(turn, idx) in turns" :key="idx" :class="['turn', `turn--${turn.role}`]">
        <div v-if="turn.role === 'system'" class="turn__bubble turn__bubble--system">
          <div v-for="(line, i) in turn.content.split('\n')" :key="i">{{ line }}</div>
        </div>
        <div v-else-if="turn.role === 'user'" class="turn__bubble turn__bubble--user">
          {{ turn.content }}
        </div>
        <div v-else class="turn__bubble turn__bubble--assistant">
          <div v-if="turn.toolLog && turn.toolLog.length" class="turn__tools">
            <div
              v-for="(tool, ti) in turn.toolLog"
              :key="ti"
              class="tool"
            >
              <div class="tool__head" @click="toggleTool(idx * 1000 + ti)">
                <span class="tool__icon">{{ tool.result?.ok ? '✓' : '✗' }}</span>
                <span class="tool__name">{{ toolSummary(tool) }}</span>
                <span v-if="!isToolExpanded(idx * 1000 + ti)" class="tool__caret">▸</span>
                <span v-else class="tool__caret">▾</span>
              </div>
              <div v-if="isToolExpanded(idx * 1000 + ti)" class="tool__body">
                <div class="tool__section">
                  <div class="tool__label">参数</div>
                  <pre class="tool__pre">{{ JSON.stringify(tool.arguments, null, 2) }}</pre>
                </div>
                <div class="tool__section">
                  <div class="tool__label">{{ tool.result?.ok ? '结果' : '错误' }}</div>
                  <pre class="tool__pre">{{ JSON.stringify(tool.result, null, 2) }}</pre>
                </div>
              </div>
            </div>
          </div>
          <div v-if="turn.pending" class="turn__pending">
            <span class="dot-flashing"></span>
            <span>agent 思考中…</span>
          </div>
          <div v-else-if="turn.content" class="turn__reply">{{ turn.content }}</div>
        </div>
      </div>
    </div>
    <div class="agent-input">
      <el-input
        v-model="input"
        type="textarea"
        :rows="2"
        placeholder="描述调整需求，例如：把『缓存局部性』挂到内存地址章节，和它建立 RELATED_TO 关系"
        :disabled="loading"
        @keydown="onKeydown"
      />
      <el-button
        type="primary"
        :icon="Promotion"
        :loading="loading"
        @click="send"
      >
        发送
      </el-button>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;

.teacher-agent {
  display: flex;
  flex-direction: column;
  background: $color-bg-surface;
  border: 1px solid $color-border;
  border-radius: $radius-md;
  overflow: hidden;
  height: 520px;
}

.agent-messages {
  flex: 1;
  overflow-y: auto;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  background: $color-bg-soft;
}

.turn {
  display: flex;
  width: 100%;

  &--user { justify-content: flex-end; }
  &--assistant { justify-content: flex-start; }
  &--system { justify-content: center; }
}

.turn__bubble {
  max-width: 88%;
  padding: 10px 14px;
  border-radius: $radius-md;
  font-size: 14px;
  line-height: 1.55;
  word-break: break-word;
  white-space: pre-wrap;

  &--user {
    background: $color-primary;
    color: #fff;
    border-bottom-right-radius: 4px;
  }
  &--assistant {
    background: #fff;
    color: $color-text-primary;
    border: 1px solid $color-border-light;
    border-bottom-left-radius: 4px;
  }
  &--system {
    background: rgba($color-warning, 0.08);
    color: $color-text-secondary;
    font-size: 12.5px;
    border: 1px dashed $color-warning;
  }
}

.turn__tools {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 8px;
}

.tool {
  background: rgba($color-primary, 0.05);
  border: 1px solid rgba($color-primary, 0.2);
  border-radius: 6px;
  overflow: hidden;
}

.tool__head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  cursor: pointer;
  user-select: none;
  font-size: 13px;
}

.tool__icon {
  width: 18px;
  height: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  font-size: 12px;
  color: #fff;
  background: $color-success;

  .tool:has(.tool__head .tool__icon:has(+ .tool__name)) & {
    background: $color-success;
  }
}

.tool__name {
  flex: 1;
  font-weight: 500;
}

.tool__caret {
  color: $color-text-secondary;
  font-size: 12px;
}

.tool__body {
  padding: 0 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tool__section {
  background: #fff;
  border-radius: 4px;
  padding: 6px 8px;
  border: 1px solid $color-border-light;
}

.tool__label {
  font-size: 11px;
  color: $color-text-secondary;
  margin-bottom: 4px;
  letter-spacing: 0.04em;
}

.tool__pre {
  font-family: $font-family-mono;
  font-size: 11.5px;
  margin: 0;
  max-height: 200px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

.turn__pending {
  display: flex;
  align-items: center;
  gap: 8px;
  color: $color-text-secondary;
  font-size: 13px;
}

.turn__reply {
  font-size: 14px;
}

.agent-input {
  display: flex;
  gap: 10px;
  padding: 10px 12px;
  border-top: 1px solid $color-border-light;
  background: #fff;
  align-items: stretch;

  :deep(.el-input) {
    flex: 1;
  }
  :deep(.el-textarea__inner) {
    resize: none;
  }
}

.dot-flashing {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: $color-text-secondary;
  animation: dot-flash 1.4s infinite linear;
}

@keyframes dot-flash {
  0%, 80%, 100% { opacity: 0.3; transform: scale(0.8); }
  40% { opacity: 1; transform: scale(1); }
}
</style>