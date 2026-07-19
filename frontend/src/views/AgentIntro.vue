<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Connection, Document, ChatDotRound } from '@element-plus/icons-vue'
import { getAgentIntroduction } from '@/api/agentConfig'
import type { AgentConfigOut } from '@/types/api'

const router = useRouter()
const agent = ref<AgentConfigOut | null>(null)
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    agent.value = await getAgentIntroduction()
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="page" v-loading="loading">
    <section v-if="agent" class="intro-hero">
      <div><div class="intro-hero__eyebrow">{{ agent.code }} · {{ agent.version }}</div><h1>{{ agent.name }}</h1><p>{{ agent.description }}</p><div class="intro-actions"><el-button type="primary" :icon="Connection" @click="router.push('/courses')">调用智能体</el-button><el-button :icon="ChatDotRound" @click="router.push('/chat')">智能对话</el-button></div></div>
      <div class="intro-badge">KG</div>
    </section>

    <section v-if="agent" class="section">
      <div class="section__title">核心能力</div>
      <div class="capability-grid"><article v-for="capability in agent.capabilities" :key="capability"><el-icon><Document /></el-icon><span>{{ capability }}</span></article></div>
    </section>

    <div v-if="agent" class="details-grid">
      <section class="section"><div class="section__title">工作流程</div><ol><li>上传 PDF、PPTX、DOCX 等课程资料</li><li>解析、分块并通过 Qwen Embedding 写入 Chroma</li><li>构建章节、知识点、关系和证据链</li><li>教师审核并发布图谱</li><li>通过 RAG 对话和导出接口使用结果</li></ol></section>
      <section class="section"><div class="section__title">当前配置</div><dl><dt>版本</dt><dd>{{ agent.version }}</dd><dt>调用次数</dt><dd>{{ agent.usage_count }}</dd><dt>状态</dt><dd>{{ agent.is_active ? '已启用' : '已停用' }}</dd><dt>默认智能体</dt><dd>{{ agent.is_default ? '是' : '否' }}</dd></dl></section>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../styles/variables.scss' as *;

.intro-hero { display: flex; justify-content: space-between; align-items: center; padding: 40px; margin-bottom: 20px; border-radius: $radius-lg; color: #fff; background: linear-gradient(135deg, #163e94, #2d6cdf); }
.intro-hero h1 { margin: 8px 0 12px; font-size: 32px; }
.intro-hero p { max-width: 720px; line-height: 1.8; opacity: 0.85; }
.intro-hero__eyebrow { font-family: $font-family-mono; opacity: 0.7; }
.intro-badge { width: 120px; height: 120px; border-radius: 28px; display: flex; align-items: center; justify-content: center; font-size: 36px; font-weight: 700; background: rgba(255, 255, 255, 0.14); }
.intro-actions { display: flex; gap: 10px; margin-top: 20px; }
.capability-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
.capability-grid article { display: flex; align-items: center; gap: 10px; padding: 16px; border: 1px solid $color-border-light; border-radius: $radius-md; }
.details-grid { display: grid; grid-template-columns: 1.5fr 1fr; gap: 16px; }
ol { margin: 0; padding-left: 22px; line-height: 2.2; }
dl { display: grid; grid-template-columns: 120px 1fr; gap: 12px; }
dt { color: $color-text-secondary; }
dd { margin: 0; color: $color-text-strong; }
</style>
