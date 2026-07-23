<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Check,
  Close,
  View,
  EditPen,
} from '@element-plus/icons-vue'
import { IMPORTANCE_LABEL, STATUS_LABEL, STATUS_TAG_TYPE } from '@/utils/constants'
import type {
  DocumentOut,
  EvidenceOut,
  KpStatus,
  KnowledgePointOut,
} from '@/types/api'

const props = defineProps<{
  data: KnowledgePointOut[]
  documents: DocumentOut[]
  loading?: boolean
  evidenceMap?: Record<number, EvidenceOut[]>
  chapterMap?: Record<number, string>
}>()

const emit = defineEmits<{
  (e: 'view-evidence', kp: KnowledgePointOut): void
  (e: 'edit', kp: KnowledgePointOut): void
  (e: 'approve', kp: KnowledgePointOut): void
  (e: 'reject', kp: KnowledgePointOut): void
  (e: 'selection-change', rows: KnowledgePointOut[]): void
}>()

const selection = ref<KnowledgePointOut[]>([])

const importanceType = (level: string) => {
  if (level === 'high') return 'danger'
  if (level === 'medium') return 'warning'
  return 'info'
}

const importanceShort = (level: string) => {
  if (level === 'high') return '高'
  if (level === 'medium') return '中'
  return '低'
}

const chapterTitle = (id?: number | null) => {
  if (!id) return '未归属'
  return props.chapterMap?.[id] || `章节 #${id}`
}

const difficultyDots = (d: number) => '●'.repeat(d || 0) + '○'.repeat(5 - (d || 0))

function onSelection(rows: KnowledgePointOut[]) {
  selection.value = rows
  emit('selection-change', rows)
}

function viewEvidence(row: unknown) {
  emit('view-evidence', row as KnowledgePointOut)
}

function editRow(row: unknown) {
  emit('edit', row as KnowledgePointOut)
}

function approveRow(row: unknown) {
  emit('approve', row as KnowledgePointOut)
}

function rejectRow(row: unknown) {
  emit('reject', row as KnowledgePointOut)
}

function evidenceCount(id: number) {
  return props.evidenceMap?.[id]?.length ?? 0
}

function firstEvidence(id: number): string {
  const ev = props.evidenceMap?.[id]?.[0]
  if (!ev) return ''
  // 显示 60 字片段，避免太宽
  const q = (ev.quote || '').trim()
  return q.length > 60 ? q.slice(0, 60) + '…' : q
}

function firstEvidenceLocation(id: number): string {
  const ev = props.evidenceMap?.[id]?.[0]
  if (!ev) return ''
  const parts: string[] = []
  if (ev.page_number) parts.push(`第 ${ev.page_number} 页`)
  else if (ev.slide_number) parts.push(`第 ${ev.slide_number} 张`)
  if (ev.chunk_code) parts.push(ev.chunk_code)
  return parts.join(' · ')
}
</script>

<template>
  <el-table
    :data="data"
    :loading="loading"
    stripe
    row-key="id"
    height="100%"
    @selection-change="onSelection"
  >
    <el-table-column type="selection" width="40" />
    <el-table-column prop="name" label="知识点" min-width="180" show-overflow-tooltip>
      <template #default="{ row }">
        <div class="kp-cell">
          <span class="kp-name">{{ row.name }}</span>
          <span class="kp-code">{{ row.kp_code }}</span>
        </div>
      </template>
    </el-table-column>
    <el-table-column label="章节" min-width="120" show-overflow-tooltip>
      <template #default="{ row }">
        <span class="muted">{{ chapterTitle(row.chapter_id) }}</span>
      </template>
    </el-table-column>
    <el-table-column label="难度" width="80" align="center">
      <template #default="{ row }">
        <span class="difficulty-dots" :title="`难度 ${row.difficulty}/5`">{{ difficultyDots(row.difficulty) }}</span>
      </template>
    </el-table-column>
    <el-table-column label="重要性" width="62" align="center">
      <template #default="{ row }">
        <el-tag :type="importanceType(row.importance)" size="small" effect="plain">
          {{ importanceShort(row.importance) }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column label="置信度" width="80" align="center">
      <template #default="{ row }">
        <span :class="['conf', row.confidence >= 0.8 ? 'conf-high' : row.confidence >= 0.5 ? 'conf-mid' : 'conf-low']">
          {{ (row.confidence * 100).toFixed(0) }}%
        </span>
      </template>
    </el-table-column>
    <el-table-column label="证据" width="60" align="center">
      <template #default="{ row }">
        <span :class="['ev-count', evidenceCount(row.id) > 0 ? 'ev-yes' : 'ev-no']">
          {{ evidenceCount(row.id) || '—' }}
        </span>
      </template>
    </el-table-column>
    <el-table-column label="原文引用" min-width="260" show-overflow-tooltip>
      <template #default="{ row }">
        <div v-if="firstEvidence(row.id)" class="ev-quote" @click="viewEvidence(row)">
          <span class="ev-quote__loc">
            {{ firstEvidenceLocation(row.id) }}
          </span>
          <span class="ev-quote__text">{{ firstEvidence(row.id) }}</span>
        </div>
        <span v-else class="muted">—</span>
      </template>
    </el-table-column>
    <el-table-column label="状态" width="80">
      <template #default="{ row }">
        <span :class="['status-tag', `status-${row.status}`]">{{ STATUS_LABEL[row.status as KpStatus] || row.status }}</span>
      </template>
    </el-table-column>
    <el-table-column label="操作" width="150" fixed="right">
      <template #default="{ row }">
        <div class="row-actions">
          <el-button link type="primary" :icon="View" size="small" @click="viewEvidence(row)" title="查看证据" />
          <el-button link type="primary" :icon="EditPen" size="small" @click="editRow(row)" title="编辑" />
          <el-button
            link
            type="success"
            :icon="Check"
            size="small"
            :disabled="row.status === 'approved'"
            @click="approveRow(row)"
            title="通过"
          />
          <el-button
            link
            type="danger"
            :icon="Close"
            size="small"
            :disabled="row.status === 'rejected'"
            @click="rejectRow(row)"
            title="驳回"
          />
        </div>
      </template>
    </el-table-column>
  </el-table>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.kp-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.kp-name {
  font-weight: 500;
  color: $color-text-strong;
}

.kp-code {
  font-size: $font-size-mini;
  color: $color-text-secondary;
  font-family: $font-family-mono;
}

.difficulty-dots {
  color: $color-warning;
  letter-spacing: 1px;
  font-size: 12px;
}

.conf {
  font-weight: 600;
  &-high { color: $color-success; }
  &-mid { color: $color-warning; }
  &-low { color: $color-text-secondary; }
}

.ev-count {
  font-weight: 500;
  &.ev-yes { color: $color-success; }
  &.ev-no { color: $color-text-placeholder; }
}

.ev-quote {
  display: flex;
  flex-direction: column;
  gap: 2px;
  cursor: pointer;
  padding: 2px 0;

  &__loc {
    font-size: 11px;
    color: $color-primary;
    font-weight: 500;
  }
  &__text {
    font-size: 12px;
    color: $color-text-regular;
    line-height: 1.4;
    font-style: italic;
  }
  &:hover {
    .ev-quote__text { color: $color-primary; text-decoration: underline; }
  }
}

.status-tag {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 4px;
  &.status-pending { color: $color-warning; background: rgba($color-warning, 0.1); }
  &.status-approved { color: $color-success; background: rgba($color-success, 0.1); }
  &.status-rejected { color: $color-text-secondary; background: rgba($color-text-secondary, 0.1); }
  &.status-modified { color: $color-primary; background: rgba($color-primary, 0.1); }
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 0;
  flex-wrap: nowrap;
  white-space: nowrap;

  :deep(.el-button) {
    padding: 4px;
    font-size: $font-size-help;
  }
}
</style>
