<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, Loading, Upload, VideoPlay, WarningFilled } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useCourseStore } from '@/stores/course'
import { useGraphStore } from '@/stores/graph'
import { formatDate } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const courseStore = useCourseStore()
const graphStore = useGraphStore()

const courseId = computed(() => Number(route.params.courseId))
const summary = computed(() => courseStore.summary)

onMounted(async () => {
  await courseStore.fetchSummary(courseId.value)
  await Promise.all([
    graphStore.fetchQuality(courseId.value),
    graphStore.fetchVersions(courseId.value),
  ])
})

const qualityIssues = computed(() => graphStore.quality?.issues || [])
const issueStats = computed(() => {
  const map: Record<string, number> = {}
  qualityIssues.value.forEach((i) => {
    map[i.issue_type] = (map[i.issue_type] || 0) + 1
  })
  return map
})

const stages = [
  { key: 'parse', label: '文档解析' },
  { key: 'extract', label: '知识点抽取' },
  { key: 'relation', label: '关系构建' },
  { key: 'review', label: '等待审核' },
  { key: 'publish', label: '发布' },
]

const currentStageIndex = computed(() => {
  if (!summary.value) return 0
  const s = summary.value
  // 没有文档 → 第 0 步（还没解析）
  if (!s.document_count) return 0
  // 有文档但没抽出知识点 → 第 1 步（解析完）
  if (!s.knowledge_point_count) return 1
  // 有知识点但没建关系 → 第 2 步（抽取完）
  if (!s.relation_count) return 2
  // 有关系但有 high issue → 还在等审核
  if (qualityIssues.value.some((i) => i.severity === 'high')) return 3
  // 全跑完 → 发布阶段
  return 4
})

function go(path: string) {
  router.push(`/courses/${courseId.value}/${path}`)
}
</script>

<template>
  <div class="overview-page">
    <section class="section">
      <div class="overview-hero">
        <div>
          <div class="overview-hero__title">{{ summary?.course.course_name }}</div>
          <div class="overview-hero__meta">
            <span>代码 {{ summary?.course.course_code }}</span>
            <span>学科 {{ summary?.course.subject || '-' }}</span>
            <span>创建于 {{ formatDate(summary?.course.created_at, false) }}</span>
          </div>
        </div>
        <div class="overview-hero__stats">
          <div>
            <div class="metric-label">当前版本</div>
            <div class="metric-value metric-value--lg">V{{ String(summary?.course.active_version_id ?? 0).padStart(3, '0') }}</div>
          </div>
          <div>
            <div class="metric-label">质量评分</div>
            <div class="metric-value metric-value--lg metric-value--score">
              {{ graphStore.quality?.score ?? '—' }}
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section__title">建设进度</div>
      <el-steps :active="currentStageIndex" finish-status="success" align-center>
        <el-step v-for="s in stages" :key="s.key" :title="s.label" />
      </el-steps>
    </section>

    <section class="section">
      <div class="section__title">待处理事项</div>
      <div class="pending-grid">
        <div class="pending-card">
          <div class="pending-card__value">{{ summary?.knowledge_point_count ?? 0 }}</div>
          <div class="pending-card__label">知识点总数</div>
          <el-button link type="primary" @click="go('knowledge-points')">查看</el-button>
        </div>
        <div class="pending-card">
          <div class="pending-card__value">{{ summary?.relation_count ?? 0 }}</div>
          <div class="pending-card__label">关系总数</div>
          <el-button link type="primary" @click="go('relations')">查看</el-button>
        </div>
        <div class="pending-card pending-card--warning">
          <div class="pending-card__value">{{ summary?.pending_review_count ?? 0 }}</div>
          <div class="pending-card__label">待审核项</div>
          <el-button link type="primary" @click="go('knowledge-points')">去审核</el-button>
        </div>
        <div class="pending-card pending-card--danger">
          <div class="pending-card__value">{{ issueStats.prerequisite_cycle || 0 }}</div>
          <div class="pending-card__label">疑似环路</div>
          <el-button link type="primary" @click="go('quality')">查看报告</el-button>
        </div>
        <div class="pending-card">
          <div class="pending-card__value">{{ issueStats.duplicate_knowledge_point || 0 }}</div>
          <div class="pending-card__label">疑似重复</div>
          <el-button link type="primary" @click="go('quality')">查看报告</el-button>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section__title">快捷操作</div>
      <div class="quick-actions">
        <el-button :icon="Upload" @click="go('documents')">上传文档</el-button>
        <el-button :icon="VideoPlay" type="primary" @click="go('build')">启动构建</el-button>
        <el-button :icon="Check" @click="go('knowledge-points')">继续审核</el-button>
        <el-button :icon="WarningFilled" @click="go('quality')">查看质量报告</el-button>
        <el-button :icon="Loading" @click="go('exports')">导出图谱</el-button>
      </div>
    </section>

    <section class="section">
      <div class="section__title">最近版本</div>
      <el-table :data="graphStore.versions" empty-text="尚未生成版本">
        <el-table-column prop="version_code" label="版本号" width="140" />
        <el-table-column prop="version_name" label="名称" min-width="160" />
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="质量分" width="120">
          <template #default="{ row }">{{ Math.round(row.quality_score) }}</template>
        </el-table-column>
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.overview-hero {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 24px;

  &__title {
    font-size: 18px;
    font-weight: 600;
  }

  &__meta {
    margin-top: 6px;
    display: flex;
    gap: 16px;
    color: $color-text-secondary;
    font-size: $font-size-help;
  }

  &__stats {
    display: flex;
    gap: 32px;
  }
}

.pending-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.pending-card {
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
  padding: 12px 14px;
  background: $color-bg-surface;

  &__value {
    font-size: 22px;
    font-weight: 600;
  }
  &__label {
    color: $color-text-secondary;
    font-size: $font-size-help;
    margin-bottom: 6px;
  }

  &--warning {
    background: rgba($color-warning, 0.04);
    border-color: rgba($color-warning, 0.35);
    .pending-card__value { color: $color-warning; }
  }

  &--danger {
    background: rgba($color-danger, 0.04);
    border-color: rgba($color-danger, 0.35);
    .pending-card__value { color: $color-danger; }
  }
}

.quick-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.metric-label {
  font-size: $font-size-help;
  color: $color-text-secondary;
}

.metric-value {
  font-size: 14px;
  font-weight: 600;
  color: $color-text-primary;
  &--lg { font-size: 22px; }
  &--score { color: $color-primary; }
}
</style>
