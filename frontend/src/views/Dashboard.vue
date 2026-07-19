<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Document, Reading, Share, Connection, VideoPlay } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useAuthStore } from '@/stores/auth'
import { getDashboard } from '@/api/dashboard'
import { formatDate, relativeTime } from '@/utils/format'
import type { DashboardOut } from '@/types/api'

const auth = useAuthStore()
const router = useRouter()
const loading = ref(false)
const dashboard = ref<DashboardOut>({
  kpis: { course_count: 0, document_count: 0, knowledge_point_count: 0, pending_review_count: 0, failed_task_count: 0 },
  recent_tasks: [],
  pending_courses: [],
  health: { score: 0, high_risk: 0, duplicates: 0, no_evidence: 0, low_confidence: 0 },
})

onMounted(async () => {
  loading.value = true
  try {
    dashboard.value = await getDashboard()
  } finally {
    loading.value = false
  }
})

const kpis = computed(() => [
  { label: '我的课程', value: dashboard.value.kpis.course_count, icon: Reading, tone: 'primary' as const },
  { label: '文档', value: dashboard.value.kpis.document_count, icon: Document, tone: 'neutral' as const },
  { label: '知识点', value: dashboard.value.kpis.knowledge_point_count, icon: Connection, tone: 'neutral' as const },
  { label: '待审核', value: dashboard.value.kpis.pending_review_count, icon: Share, tone: 'warning' as const, action: '/courses' },
  { label: '失败任务', value: dashboard.value.kpis.failed_task_count, icon: VideoPlay, tone: 'danger' as const },
])

const recentTasks = computed(() => dashboard.value.recent_tasks)
const pendingCourses = computed(() => dashboard.value.pending_courses)
const health = computed(() => dashboard.value.health)

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 12) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const today = computed(() => {
  const d = new Date()
  return formatDate(d.toISOString(), false) + ' · ' + d.toLocaleDateString('zh-CN', { weekday: 'long' })
})

function goCourse(courseId: number, tab?: string) {
  const path = tab ? `/courses/${courseId}/${tab}` : `/courses/${courseId}`
  router.push(path)
}
</script>

<template>
  <div class="page dashboard">
    <header class="dashboard-hero">
      <div>
        <div class="dashboard-hero__date">{{ today }}</div>
        <div class="dashboard-hero__title">
          {{ greeting }}，{{ auth.user?.full_name || auth.user?.username }}
        </div>
        <div class="dashboard-hero__subtitle">以下是当前课程建设的概览，从这里可以进入审核、构建与导出</div>
      </div>
      <div class="dashboard-hero__actions">
        <el-button size="default" @click="router.push('/courses')">查看课程</el-button>
        <el-button type="primary" size="default" @click="router.push('/courses')">+ 新建课程</el-button>
      </div>
    </header>

    <section class="kpi-row">
      <div
        v-for="k in kpis"
        :key="k.label"
        class="kpi-card"
        :class="`kpi-card--${k.tone}`"
        @click="k.action && router.push(k.action)"
      >
        <div class="kpi-card__icon">
          <el-icon><component :is="k.icon" /></el-icon>
        </div>
        <div class="kpi-card__body">
          <div class="kpi-card__value">{{ k.value }}</div>
          <div class="kpi-card__label">{{ k.label }}</div>
        </div>
      </div>
    </section>

    <div class="dashboard-grid">
      <section class="section dashboard-section">
        <div class="section__title">
          <div>
            <span>最近任务</span>
            <span class="help-text">仅展示最近 4 条</span>
          </div>
          <el-button link type="primary" @click="router.push('/logs')">查看全部 <el-icon><ArrowRight /></el-icon></el-button>
        </div>
        <el-table :data="recentTasks" stripe class="dashboard-table">
          <el-table-column prop="course" label="课程" min-width="140" />
          <el-table-column prop="stage" label="阶段" min-width="120" />
          <el-table-column label="状态" width="120">
            <template #default="{ row }">
              <StatusTag :status="row.status" />
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="140">
            <template #default="{ row }">{{ relativeTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="80" align="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="goCourse(row.course_id, 'build')">查看</el-button>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <section class="section dashboard-section">
        <div class="section__title">
          <div>
            <span>质量与状态</span>
            <span class="help-text">本工作台整体健康度</span>
          </div>
        </div>
        <div class="health">
          <div class="health__score">
            <div class="health__score-value">{{ health.score }}</div>
            <div class="health__score-label">综合评分</div>
            <div class="health__score-trend">实时统计</div>
          </div>
          <ul class="health__list">
            <li>
              <span class="health__dot health__dot--warning" />
              <span>高风险环路</span>
              <strong class="numeric">{{ health.high_risk }}</strong>
            </li>
            <li>
              <span class="health__dot health__dot--info" />
              <span>疑似重复</span>
              <strong class="numeric">{{ health.duplicates }}</strong>
            </li>
            <li>
              <span class="health__dot health__dot--info" />
              <span>无证据</span>
              <strong class="numeric">{{ health.no_evidence }}</strong>
            </li>
            <li>
              <span class="health__dot health__dot--muted" />
              <span>低置信度</span>
              <strong class="numeric">{{ health.low_confidence }}</strong>
            </li>
          </ul>
        </div>
      </section>
    </div>

    <section class="section">
      <div class="section__title">
        <div>
          <span>待处理课程</span>
          <span class="help-text">按待审核数倒序</span>
        </div>
        <el-button link type="primary" @click="router.push('/courses')">
          全部课程 <el-icon><ArrowRight /></el-icon>
        </el-button>
      </div>
      <div class="course-grid" v-loading="loading">
        <article
          v-for="c in pendingCourses"
          :key="c.id"
          class="course-card"
          @click="goCourse(c.id)"
        >
          <header class="course-card__head">
            <div class="course-card__title">
              <div class="course-card__name">{{ c.name }}</div>
              <div class="course-card__code">{{ c.code }} · {{ c.subject }}</div>
            </div>
            <StatusTag :status="c.status" />
          </header>
          <div class="course-card__metrics">
            <div class="metric">
              <div class="metric__value numeric">{{ c.pending }}</div>
              <div class="metric__label">待审知识点</div>
            </div>
            <div class="metric">
              <div class="metric__value numeric">{{ c.relation }}</div>
              <div class="metric__label">待审关系</div>
            </div>
            <div class="metric metric--accent">
              <div class="metric__value numeric">{{ c.score }}</div>
              <div class="metric__label">质量评分</div>
            </div>
          </div>
          <footer class="course-card__foot">
            <el-button size="small" plain @click.stop="goCourse(c.id, 'build')">构建</el-button>
            <el-button size="small" type="primary" @click.stop="goCourse(c.id, 'knowledge-points')">
              进入审核
            </el-button>
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.dashboard {
  &-hero {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 20px;

    &__date {
      font-size: $font-size-help;
      color: $color-text-secondary;
      font-variant-numeric: tabular-nums;
    }

    &__title {
      margin-top: 4px;
      font-size: 26px;
      font-weight: 600;
      color: $color-text-strong;
      letter-spacing: -0.01em;
    }

    &__subtitle {
      margin-top: 6px;
      color: $color-text-regular;
      font-size: 13px;
    }

    &__actions {
      display: flex;
      gap: 8px;
    }
  }

  &-grid {
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 16px;
    margin-bottom: 16px;
  }

  &-section {
    margin-bottom: 0;
  }

  &-table {
    :deep(.el-table__cell) {
      padding: 8px 0;
    }
  }
}

.kpi-row {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.kpi-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  background: $color-bg-surface;
  border: 1px solid $color-border-light;
  border-radius: $radius-lg;
  transition: border-color $motion-base $ease-standard, box-shadow $motion-base $ease-standard;
  cursor: default;

  &:hover {
    border-color: rgba($color-primary, 0.3);
    box-shadow: $shadow-sm;
  }

  &__icon {
    width: 36px;
    height: 36px;
    border-radius: $radius-md;
    display: flex;
    align-items: center;
    justify-content: center;
    background: $color-primary-soft;
    color: $color-primary;
    font-size: 18px;
  }

  &__body {
    flex: 1;
  }

  &__value {
    font-size: 22px;
    font-weight: 600;
    color: $color-text-strong;
    letter-spacing: -0.01em;
    line-height: 1.2;
  }

  &__label {
    margin-top: 2px;
    color: $color-text-secondary;
    font-size: $font-size-help;
  }

  &--warning {
    background: linear-gradient(180deg, #fff8ef 0%, #fff 100%);
    border-color: rgba($color-warning, 0.3);
    .kpi-card__icon { background: $color-warning-soft; color: $color-warning; }
  }

  &--danger {
    background: linear-gradient(180deg, #fef0f0 0%, #fff 100%);
    border-color: rgba($color-danger, 0.3);
    .kpi-card__icon { background: $color-danger-soft; color: $color-danger; }
  }
}

.health {
  display: grid;
  grid-template-columns: 140px 1fr;
  gap: 20px;
  align-items: center;

  &__score {
    text-align: center;
    padding: 12px;
    border-right: 1px solid $color-border-light;

    &-value {
      font-size: 40px;
      font-weight: 700;
      color: $color-primary;
      line-height: 1.1;
      letter-spacing: -0.02em;
    }
    &-label {
      margin-top: 4px;
      font-size: 12px;
      color: $color-text-secondary;
    }
    &-trend {
      margin-top: 6px;
      font-size: 11px;
      color: $color-success;
      font-weight: 500;
    }
  }

  &__list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;

    li {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 6px 0;
      font-size: 13px;
      color: $color-text-regular;
      strong {
        margin-left: auto;
        color: $color-text-strong;
        font-size: 14px;
      }
    }
  }

  &__dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;

    &--warning { background: $color-warning; }
    &--info { background: $color-primary; }
    &--muted { background: $color-neutral-300; }
  }
}

.course-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 12px;
}

.course-card {
  border: 1px solid $color-border-light;
  border-radius: $radius-lg;
  padding: 14px 16px;
  background: $color-bg-surface;
  cursor: pointer;
  transition: box-shadow $motion-base $ease-standard, border-color $motion-base $ease-standard, transform $motion-base $ease-standard;

  &:hover {
    border-color: rgba($color-primary, 0.4);
    box-shadow: $shadow-md;
    transform: translateY(-1px);
  }

  &__head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
  }

  &__name {
    font-weight: 600;
    color: $color-text-strong;
    font-size: 14px;
  }

  &__code {
    margin-top: 2px;
    font-size: 11px;
    color: $color-text-secondary;
    font-family: $font-family-mono;
  }

  &__metrics {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin: 14px 0 12px;
    padding: 10px 0;
    border-top: 1px dashed $color-border-light;
    border-bottom: 1px dashed $color-border-light;
  }

  &__foot {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
  }
}

.metric {
  text-align: center;
  &__value {
    font-size: 18px;
    font-weight: 600;
    color: $color-text-strong;
  }
  &__label {
    margin-top: 2px;
    color: $color-text-secondary;
    font-size: 11px;
  }
  &--accent .metric__value { color: $color-primary; }
}
</style>
