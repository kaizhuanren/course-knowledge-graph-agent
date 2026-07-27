<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Warning, MagicStick, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useGraphStore } from '@/stores/graph'
import { ISSUE_LABEL, SEVERITY_LABEL, SEVERITY_TAG_TYPE } from '@/utils/constants'
import { formatDate } from '@/utils/format'
import { qualityIssueRoute } from '@/utils/quality'
import * as graphApi from '@/api/graph'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()
const versionId = computed(() => graphStore.activeVersionId ?? null)

async function refresh() {
  await graphStore.fetchQuality(courseId.value)
}

onMounted(refresh)

const report = computed(() => graphStore.quality)
const issues = computed(() => report.value?.issues || [])
const issueStats = computed(() => {
  const map: Record<string, number> = {}
  for (const i of issues.value) map[i.issue_type] = (map[i.issue_type] || 0) + 1
  return map
})

const orderedIssueTypes = [
  'prerequisite_cycle',
  'duplicate_knowledge_point',
  'no_evidence_kp',
  'no_evidence_relation',
  'low_confidence_kp',
  'isolated_knowledge_point',
]

const repairing = ref(false)
const repairLog = ref<{
  rounds: Array<{
    round: number
    actions: any[]
    score_after: number
    issues_before: number
    issues_after: number
  }>
  model_name: string | null
  target_reached: boolean
  final_score: number
  final_issue_count: number
  needs_human_count: number
  needs_human_sample: any[]
} | null>(null)

async function runAutoRepair() {
  if (!versionId.value) {
    ElMessage.warning('未找到当前图谱版本')
    return
  }
  try {
    await ElMessageBox.confirm(
      '将使用默认 DeepSeek Flash 模型并发审核疑似重复、连接孤立节点、拆除先修环路并补齐关系证据。系统会自动迭代，直到剩余问题少于 10 或无法继续改善。',
      'AI 自动迭代修复',
      { confirmButtonText: '开始修复', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  repairing.value = true
  repairLog.value = null
  try {
    const result = await graphApi.autoRepair({
      course_id: courseId.value,
      version_id: versionId.value,
      max_rounds: 8,
      target_issue_count: 9,
    })
    repairLog.value = result as any
    if (result.target_reached) {
      ElMessage.success(`修复完成：问题已降至 ${result.final_issue_count} 项`)
    } else {
      ElMessage.warning(`自动修复结束：仍有 ${result.final_issue_count} 项待处理`)
    }
    await refresh()
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || err?.message || '修复失败')
  } finally {
    repairing.value = false
  }
}

function goFix(type: string) {
  router.push(qualityIssueRoute(courseId.value, type))
}
</script>

<template>
  <div class="quality-page">
    <section class="section quality-hero">
      <div class="quality-hero__score">
        <div class="quality-hero__score-value">{{ Math.round(report?.score ?? 0) }}</div>
        <div class="quality-hero__score-label">质量评分</div>
      </div>
      <div class="quality-hero__metrics">
        <div class="metric">
          <div class="metric__value">{{ issues.length }}</div>
          <div class="metric__label">问题总数</div>
        </div>
        <div class="metric metric--warning">
          <div class="metric__value">{{ issues.filter((i) => i.severity === 'high').length }}</div>
          <div class="metric__label">高风险</div>
        </div>
        <div class="metric">
          <div class="metric__value">{{ issues.filter((i) => i.severity === 'medium').length }}</div>
          <div class="metric__label">中等风险</div>
        </div>
        <div class="metric">
          <div class="metric__value">{{ issues.filter((i) => i.severity === 'low').length }}</div>
          <div class="metric__label">轻微</div>
        </div>
      </div>
      <div class="quality-hero__actions">
        <el-button :icon="MagicStick" type="primary" :loading="repairing" @click="runAutoRepair">
          AI 自迭代修复
        </el-button>
        <el-button :icon="Refresh" @click="refresh">刷新</el-button>
      </div>
    </section>

    <section v-if="repairLog" class="section repair-log">
      <div class="section__title">最近一次自迭代修复</div>
      <div class="repair-summary">
        <div class="repair-summary__cell">
          <div class="cell-label">最终评分</div>
          <div class="cell-value">{{ repairLog.final_score }}</div>
        </div>
        <div class="repair-summary__cell">
          <div class="cell-label">剩余问题</div>
          <div class="cell-value">{{ repairLog.final_issue_count }}</div>
        </div>
        <div class="repair-summary__cell">
          <div class="cell-label">修复轮次</div>
          <div class="cell-value">{{ repairLog.rounds.length }}</div>
        </div>
        <div class="repair-summary__cell">
          <div class="cell-label">修复模型</div>
          <div class="cell-value cell-value--model">{{ repairLog.model_name || '规则修复' }}</div>
        </div>
      </div>
      <div class="repair-actions">
        <div v-for="r in repairLog.rounds" :key="r.round" class="repair-round">
          <div class="repair-round__title">
            第 {{ r.round }} 轮（问题 {{ r.issues_before }} → {{ r.issues_after }}，评分 {{ r.score_after }}）
          </div>
          <ul>
            <li v-for="(a, i) in r.actions" :key="i">
              <span class="action-name">{{ Object.values(a)[0] }}</span>
              <span class="action-detail">
                <template v-if="'reviewed' in a">
                  审核 {{ a.reviewed }} 对（合并 {{ a.merged }}，确认不同 {{ a.distinct }}）
                </template>
                <template v-else-if="'fixed' in a">修复 {{ a.fixed }} 个</template>
                <template v-else-if="'merged' in a">合并 {{ a.merged }} 对</template>
                <template v-else-if="'filled' in a">补充 {{ a.filled }} 条证据</template>
                <template v-else-if="'approved' in a">通过 {{ a.approved }} 个 KP</template>
                <template v-else-if="'dropped' in a">删除 {{ a.dropped }} 个孤儿</template>
              </span>
            </li>
          </ul>
        </div>
      </div>
      <div v-if="repairLog.needs_human_sample.length" class="repair-remain">
        <div class="remain-title">仍需教师确认（{{ repairLog.needs_human_count }} 项）</div>
        <ul>
          <li v-for="(item, i) in repairLog.needs_human_sample" :key="i">
            <el-tag size="small" :type="SEVERITY_TAG_TYPE[item.severity] || 'info'" effect="plain">
              {{ SEVERITY_LABEL[item.severity] }}
            </el-tag>
            {{ item.message }}
          </li>
        </ul>
      </div>
    </section>

    <section class="section">
      <div class="section__title">问题统计</div>
      <div class="stat-grid">
        <div
          v-for="type in orderedIssueTypes"
          :key="type"
          class="stat-card"
          :class="{ 'stat-card--empty': !issueStats[type] }"
          @click="issueStats[type] && goFix(type)"
        >
          <div class="stat-card__value">{{ issueStats[type] || 0 }}</div>
          <div class="stat-card__label">{{ ISSUE_LABEL[type] || type }}</div>
          <el-button v-if="issueStats[type]" link type="primary">前往修复</el-button>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section__title">问题列表</div>
      <el-table :data="issues" stripe>
        <el-table-column label="严重度" width="110">
          <template #default="{ row }">
            <el-tag :type="SEVERITY_TAG_TYPE[row.severity]" size="small" effect="plain">
              {{ SEVERITY_LABEL[row.severity] || row.severity }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="160">
          <template #default="{ row }">
            {{ ISSUE_LABEL[row.issue_type] || row.issue_type }}
          </template>
        </el-table-column>
        <el-table-column label="对象" width="140">
          <template #default="{ row }">
            {{ row.entity_type }} #{{ row.entity_id }}
          </template>
        </el-table-column>
        <el-table-column prop="message" label="描述" min-width="300" />
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="right" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="goFix(row.issue_type)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!issues.length" description="未发现问题，太棒了！" />
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.quality-hero {
  display: flex;
  align-items: center;
  gap: 24px;

  &__score {
    text-align: center;
    width: 120px;

    &-value {
      font-size: 48px;
      font-weight: 700;
      color: $color-primary;
      line-height: 1;
    }
    &-label {
      color: $color-text-secondary;
      margin-top: 4px;
    }
  }

  &__metrics {
    display: flex;
    gap: 24px;
    flex: 1;
  }

  &__actions {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
}

.metric {
  flex: 1;
  text-align: center;

  &__value {
    font-size: 24px;
    font-weight: 600;
  }
  &__label {
    color: $color-text-secondary;
    font-size: $font-size-help;
  }
  &--warning .metric__value { color: $color-warning; }
}

.repair-summary {
  display: flex;
  gap: 16px;
  margin-bottom: 16px;
}
.repair-summary__cell {
  flex: 1;
  padding: 12px;
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
  text-align: center;
  background: $color-primary-soft;
  .cell-label { font-size: 12px; color: $color-text-secondary; }
  .cell-value { font-size: 22px; font-weight: 700; color: $color-primary; }
  .cell-value--model { font-size: 14px; line-height: 28px; }
}

.repair-actions {
  .repair-round {
    margin-bottom: 12px;
    padding: 10px 12px;
    border: 1px solid $color-border-light;
    border-radius: $radius-md;
  }
  .repair-round__title {
    font-weight: 600;
    margin-bottom: 6px;
    color: $color-text-primary;
  }
  ul { padding-left: 18px; color: $color-text-secondary; font-size: 13px; }
  .action-name { font-weight: 500; color: $color-text-primary; margin-right: 8px; }
  .action-detail { color: $color-success; }
}

.repair-remain {
  margin-top: 16px;
  padding: 12px;
  background: rgba($color-warning, 0.05);
  border: 1px dashed $color-warning;
  border-radius: $radius-md;
  .remain-title { font-weight: 600; color: $color-warning; margin-bottom: 8px; }
  ul { padding-left: 18px; }
  li { margin-bottom: 4px; font-size: 13px; }
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.stat-card {
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
  padding: 12px 14px;
  cursor: pointer;
  transition: border-color 0.16s;

  &__value { font-size: 22px; font-weight: 600; }
  &__label { color: $color-text-secondary; font-size: $font-size-help; }

  &--empty { opacity: 0.6; cursor: default; }

  &:hover:not(.stat-card--empty) { border-color: rgba($color-primary, 0.4); }
}
</style>
