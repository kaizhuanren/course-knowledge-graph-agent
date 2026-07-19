<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useCourseStore } from '@/stores/course'
import { streamChat, type ChatMessage, type ChatSource } from '@/api/chat'

const courseStore = useCourseStore()
const courseId = ref<number | null>(null)
const input = ref('')
const sending = ref(false)
const messages = ref<ChatMessage[]>([])
const sources = ref<ChatSource[]>([])
let controller: AbortController | null = null

const canSend = computed(() => Boolean(input.value.trim()) && !sending.value)

onMounted(() => courseStore.fetchCourses())

async function send() {
  if (!canSend.value) return
  const content = input.value.trim()
  const history = messages.value.map((message) => ({ ...message }))
  input.value = ''
  messages.value.push({ role: 'user', content })
  messages.value.push({ role: 'assistant', content: '' })
  sources.value = []
  sending.value = true
  controller?.abort()
  controller = new AbortController()
  try {
    await streamChat(
      {
        messages: [...history, { role: 'user', content }],
        course_id: courseId.value,
        use_rag: Boolean(courseId.value),
        top_k: 5,
      },
      (event, data) => {
        if (event === 'token') {
          messages.value[messages.value.length - 1].content += String(data.content || '')
        } else if (event === 'sources') {
          sources.value = (data as { sources?: ChatSource[] }).sources || (data as unknown as ChatSource[])
        } else if (event === 'error') {
          ElMessage.error(String(data.message || '模型调用失败'))
        }
      },
      controller.signal,
    )
  } catch (error) {
    if ((error as Error).name !== 'AbortError') ElMessage.error((error as Error).message || '模型调用失败')
  } finally {
    sending.value = false
  }
}

function stop() {
  controller?.abort()
  sending.value = false
}
</script>

<template>
  <div class="chat-page">
    <section class="section chat-page__header">
      <div>
        <div class="page__title">智能对话</div>
        <div class="page__subtitle">使用 Qwen3.7 Plus，并基于课程文档进行检索增强回答</div>
      </div>
      <el-select v-model="courseId" clearable placeholder="选择课程启用 RAG" style="width: 260px">
        <el-option v-for="course in courseStore.courses" :key="course.id" :value="course.id" :label="course.course_name" />
      </el-select>
    </section>

    <section class="section chat-page__body">
      <div class="chat-page__messages">
        <el-empty v-if="!messages.length" description="输入问题开始对话" />
        <div v-for="(message, index) in messages" :key="`${index}-${message.role}`" class="chat-message" :class="`is-${message.role}`">
          <div class="chat-message__role">{{ message.role === 'user' ? '我' : 'Qwen 助手' }}</div>
          <div class="chat-message__content">{{ message.content || (sending && index === messages.length - 1 ? '正在思考…' : '') }}</div>
        </div>
      </div>

      <div v-if="sources.length" class="chat-page__sources">
        <div class="section__title">参考资料</div>
        <el-card v-for="source in sources" :key="source.chunk_id" shadow="never" class="source-card">
          <div class="source-card__meta">chunk {{ source.chunk_id }} · 文档 {{ source.document_id }}<span v-if="source.chapter_title"> · {{ source.chapter_title }}</span></div>
          <div>{{ source.quote }}</div>
        </el-card>
      </div>

      <div class="chat-page__composer">
        <el-input v-model="input" type="textarea" :rows="4" maxlength="32000" show-word-limit placeholder="请输入课程问题" @keydown.ctrl.enter="send" />
        <div class="chat-page__actions">
          <span class="muted">Ctrl + Enter 发送</span>
          <el-button v-if="sending" @click="stop">停止</el-button>
          <el-button v-else type="primary" :disabled="!canSend" @click="send">发送</el-button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use '../styles/variables.scss' as *;

.chat-page {
  padding: 24px;

  &__header,
  &__body {
    max-width: 1100px;
    margin: 0 auto 16px;
  }

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }

  &__messages {
    min-height: 360px;
    max-height: 56vh;
    overflow-y: auto;
    padding: 8px;
  }

  &__sources {
    display: grid;
    gap: 8px;
    margin-top: 16px;
  }

  &__composer {
    margin-top: 20px;
  }

  &__actions {
    display: flex;
    justify-content: flex-end;
    align-items: center;
    gap: 12px;
    margin-top: 10px;
  }
}

.chat-message {
  max-width: 82%;
  margin: 12px 0;
  padding: 12px 16px;
  border-radius: 12px;
  line-height: 1.7;
  white-space: pre-wrap;

  &__role {
    font-size: 12px;
    color: $color-text-secondary;
    margin-bottom: 4px;
  }

  &__content {
    min-height: 24px;
  }

  &.is-user {
    margin-left: auto;
    background: $color-blue-50;
  }

  &.is-assistant {
    background: $color-bg-soft;
  }
}

.source-card {
  line-height: 1.6;

  &__meta {
    color: $color-text-secondary;
    font-size: 12px;
    margin-bottom: 4px;
  }
}
</style>
