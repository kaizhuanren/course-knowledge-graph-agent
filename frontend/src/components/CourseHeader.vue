<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Calendar, Check, Promotion, View } from '@element-plus/icons-vue'
import type { CourseOut, GraphVersionOut } from '@/types/api'

const props = defineProps<{
  course: CourseOut
  pendingCount?: number
  versions?: GraphVersionOut[]
  selectedVersionId?: number | null
}>()
const emit = defineEmits<{
  (e: 'action', key: string): void
  (e: 'version-change', id: number): void
  (e: 'approve', id: number): void
  (e: 'publish', id: number): void
  (e: 'activate', id: number): void
}>()

const route = useRoute()
const router = useRouter()

const tabs = [
  { name: 'course-overview', label: '概览' },
  { name: 'course-documents', label: '文档' },
  { name: 'course-build', label: '构建' },
  { name: 'course-chapters', label: '章节' },
  { name: 'course-knowledge-points', label: '知识点' },
  { name: 'course-relations', label: '关系' },
  { name: 'course-graph', label: '图谱' },
  { name: 'course-quality', label: '质量报告' },
  { name: 'course-exports', label: '导出' },
  { name: 'course-settings', label: '设置' },
]

const active = computed(() => {
  const matched = tabs.find((t) => t.name === route.name)
  return matched?.name || 'course-overview'
})

function goTab(name: string) {
  if (name === route.name) return
  router.push({ name, params: { courseId: route.params.courseId }, query: route.query })
}

function onTabClick(pane: { paneName?: string | number }) {
  if (typeof pane.paneName === 'string') goTab(pane.paneName)
}

const versionLabel = computed(() =>
  props.course.active_version_id
    ? `V${String(props.course.active_version_id).padStart(3, '0')}`
    : '未发布',
)
const selectedVersion = computed(() => props.versions?.find((item) => item.id === props.selectedVersionId))
</script>

<template>
  <header class="course-header">
    <div class="course-header__top">
      <div class="course-header__main">
        <div class="course-header__title">
          <span class="course-header__name">{{ course.course_name }}</span>
          <span class="course-header__code">{{ course.course_code }}</span>
          <span class="course-header__divider">·</span>
          <span class="course-header__version">
            <el-icon><Calendar /></el-icon>
            已发布 {{ versionLabel }}
          </span>
        </div>
        <div class="course-header__meta">
          <span class="meta-item"><span class="meta-label">学科</span>{{ course.subject || '—' }}</span>
          <span class="meta-item"><span class="meta-label">可见性</span>{{ course.visibility }}</span>
          <span v-if="pendingCount && pendingCount > 0" class="meta-item meta-item--warning">
            <span class="meta-label">待审核</span>{{ pendingCount }} 项
          </span>
          <span class="meta-item"><span class="meta-label">更新时间</span>{{ course.updated_at?.slice(0, 10) }}</span>
        </div>
      </div>

      <div class="course-header__actions">
        <el-select
          v-if="versions?.length"
          :model-value="selectedVersionId"
          style="width: 210px"
          placeholder="选择工作版本"
          @change="emit('version-change', Number($event))"
        >
          <el-option
            v-for="version in versions"
            :key="version.id"
            :value="version.id"
            :label="`${version.version_code} · ${version.status}`"
          />
        </el-select>
        <el-button
          v-if="selectedVersion && ['draft', 'waiting_review'].includes(selectedVersion.status)"
          :icon="Check"
          :disabled="!pendingCount"
          @click="emit('approve', selectedVersion.id)"
        >
          {{ pendingCount ? `审核通过（${pendingCount}）` : '审核已完成' }}
        </el-button>
        <el-button
          v-if="selectedVersion && ['draft', 'waiting_review'].includes(selectedVersion.status)"
          type="success"
          :icon="Promotion"
          @click="emit('publish', selectedVersion.id)"
        >
          发布此版本
        </el-button>
        <el-button
          v-if="selectedVersion?.status === 'archived'"
          @click="emit('activate', selectedVersion.id)"
        >
          回滚到此版本
        </el-button>
        <el-button :icon="View" @click="emit('action', 'documents')">上传文档</el-button>
        <el-button type="primary" @click="emit('action', 'build')">启动构建</el-button>
      </div>
    </div>

    <el-tabs class="course-header__tabs" :model-value="active" @tab-click="onTabClick">
      <el-tab-pane v-for="t in tabs" :key="t.name" :name="t.name" :label="t.label" />
    </el-tabs>
  </header>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.course-header {
  background: $color-bg-surface;
  border-bottom: 1px solid $color-border-light;
  padding: 18px 24px 0;

  &__top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 14px;
  }

  &__main {
    flex: 1;
    min-width: 0;
  }

  &__title {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 22px;
    font-weight: 600;
    line-height: 1.3;
    letter-spacing: -0.01em;
    color: $color-text-strong;
    flex-wrap: wrap;
  }

  &__name {
    color: $color-text-strong;
  }

  &__code {
    color: $color-text-secondary;
    font-weight: 400;
    font-size: 14px;
    font-family: $font-family-mono;
  }

  &__divider {
    color: $color-text-placeholder;
  }

  &__version {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 12px;
    font-weight: 500;
    color: $color-blue-600;
    background: $color-blue-50;
    border: 1px solid rgba($color-blue-500, 0.2);
    padding: 2px 10px;
    border-radius: $radius-pill;
    font-family: $font-family-mono;
  }

  &__meta {
    margin-top: 8px;
    display: flex;
    flex-wrap: wrap;
    gap: 18px;
  }

  &__actions {
    display: flex;
    gap: 8px;
    flex-shrink: 0;
  }

  &__tabs {
    :deep(.el-tabs__nav-wrap::after) {
      height: 1px;
      background-color: $color-border-light;
    }
    :deep(.el-tabs__active-bar) {
      background-color: $color-primary;
      height: 2px;
    }
    :deep(.el-tabs__item) {
      font-size: 13px;
      font-weight: 500;
      color: $color-text-regular;
      padding: 0 14px;
      height: 40px;
      line-height: 40px;
      &.is-active {
        color: $color-primary;
        font-weight: 600;
      }
      &:hover {
        color: $color-primary;
      }
    }
  }
}

.meta-item {
  font-size: 12px;
  color: $color-text-secondary;
  display: inline-flex;
  align-items: center;
  gap: 6px;

  &--warning {
    color: $color-warning;
    font-weight: 600;
  }
}

.meta-label {
  color: $color-text-placeholder;
  font-size: 11px;
}
</style>
