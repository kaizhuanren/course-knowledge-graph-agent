<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Warning, WarningFilled } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useGraphStore } from '@/stores/graph'
import { ISSUE_LABEL, SEVERITY_LABEL, SEVERITY_TAG_TYPE } from '@/utils/constants'
import { formatDate } from '@/utils/format'
import { qualityIssueRoute } from '@/utils/quality'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()

onMounted(() => graphStore.fetchQuality(courseId.value))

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
        <el-table-column label="类型" width="120">
          <template #default="{ row }">
            {{ ISSUE_LABEL[row.issue_type] || row.issue_type }}
          </template>
        </el-table-column>
        <el-table-column label="对象" width="120">
          <template #default="{ row }">
            {{ row.entity_type }} #{{ row.entity_id }}
          </template>
        </el-table-column>
        <el-table-column prop="message" label="描述" min-width="240" />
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
  &--warning {
    .metric__value { color: $color-warning; }
  }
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

  &__value {
    font-size: 22px;
    font-weight: 600;
  }
  &__label {
    color: $color-text-secondary;
    font-size: $font-size-help;
  }

  &--empty {
    opacity: 0.6;
    cursor: default;
  }

  &:hover:not(.stat-card--empty) {
    border-color: rgba($color-primary, 0.4);
  }
}
</style>
