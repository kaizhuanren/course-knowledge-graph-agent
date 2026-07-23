<script setup lang="ts">
import { ref } from 'vue'
import StatusTag from './StatusTag.vue'
import {
  View,
  EditPen,
  Refresh,
  Check,
  Close,
} from '@element-plus/icons-vue'
import { RELATION_LABEL, STATUS_LABEL } from '@/utils/constants'
import type {
  DocumentOut,
  EvidenceOut,
  RelationOut,
  RelationStatus,
  RelationType,
} from '@/types/api'

const props = defineProps<{
  data: RelationOut[]
  documents?: DocumentOut[]
  evidenceMap?: Record<number, EvidenceOut[]>
  loading?: boolean
}>()

const emit = defineEmits<{
  (e: 'view-evidence', row: RelationOut): void
  (e: 'edit', row: RelationOut): void
  (e: 'reverse', row: RelationOut): void
  (e: 'approve', row: RelationOut): void
  (e: 'reject', row: RelationOut): void
  (e: 'selection-change', rows: RelationOut[]): void
}>()

function emitViewEvidence(row: RelationOut) {
  emit('view-evidence', row)
}

const selection = ref<RelationOut[]>([])

function onSelection(rows: RelationOut[]) {
  selection.value = rows
  emit('selection-change', rows)
}

function viewEvidence(row: unknown) {
  emit('view-evidence', row as RelationOut)
}

function reverseRow(row: unknown) {
  emit('reverse', row as RelationOut)
}

function editRow(row: unknown) {
  emit('edit', row as RelationOut)
}

function approveRow(row: unknown) {
  emit('approve', row as RelationOut)
}

function rejectRow(row: unknown) {
  emit('reject', row as RelationOut)
}

function evidenceCount(id: number) {
  return props.evidenceMap?.[id]?.length ?? 0
}

function firstEvidence(id: number): string {
  const ev = props.evidenceMap?.[id]?.[0]
  if (!ev) return ''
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

// 状态/置信度直接用文本，不再用 el-tag + ConfidenceBar 组件（每行 10+ 组件 → 1000+ 行 = 10000+ 组件实例）
const statusText = (s: string) => STATUS_LABEL[s as RelationStatus] || s
const confClass = (c: number) => c >= 0.8 ? 'conf-high' : c >= 0.5 ? 'conf-mid' : 'conf-low'
</script>

<template>
  <el-table
    :data="data"
    :loading="loading"
    stripe
    row-key="id"
    height="100%"
    :max-height="600"
    @selection-change="onSelection"
  >
    <el-table-column type="selection" width="40" />
    <el-table-column label="源" prop="source_code" min-width="110" show-overflow-tooltip />
    <el-table-column label="关系" width="80" align="center">
      <template #default="{ row }">
        <span class="relation-pill">
          <span class="relation-pill__arrow">→</span>
          <span class="relation-pill__type">
            {{ RELATION_LABEL[row.relation_type as RelationType] || row.relation_type }}
          </span>
        </span>
      </template>
    </el-table-column>
    <el-table-column label="目标" prop="target_code" min-width="110" show-overflow-tooltip />
    <el-table-column label="描述" min-width="140" show-overflow-tooltip>
      <template #default="{ row }">
        <span class="rel-desc">{{ row.description || '—' }}</span>
      </template>
    </el-table-column>
    <el-table-column label="置信度" width="68" align="center">
      <template #default="{ row }">
        <span :class="['conf', confClass(row.confidence)]">{{ (row.confidence * 100).toFixed(0) }}%</span>
      </template>
    </el-table-column>
    <el-table-column label="证据" width="50" align="center">
      <template #default="{ row }">
        <span :class="['ev-count', evidenceCount(row.id) > 0 ? 'ev-yes' : 'ev-no']">
          {{ evidenceCount(row.id) || '—' }}
        </span>
      </template>
    </el-table-column>
    <el-table-column label="原文引用" min-width="240" show-overflow-tooltip>
      <template #default="{ row }">
        <div v-if="firstEvidence(row.id)" class="ev-quote" @click="emitViewEvidence(row as RelationOut)">
          <span class="ev-quote__loc">{{ firstEvidenceLocation(row.id) }}</span>
          <span class="ev-quote__text">{{ firstEvidence(row.id) }}</span>
        </div>
        <span v-else class="muted">—</span>
      </template>
    </el-table-column>
    <el-table-column label="状态" width="80">
      <template #default="{ row }">
        <span :class="['status-tag', `status-${row.status}`]">{{ statusText(row.status) }}</span>
      </template>
    </el-table-column>
    <el-table-column label="操作" width="150" fixed="right">
      <template #default="{ row }">
        <div class="row-actions">
          <el-button link type="primary" :icon="View" size="small" @click="viewEvidence(row)" title="查看证据" />
          <el-button link type="primary" :icon="Refresh" size="small" @click="reverseRow(row)" title="反转方向" />
          <el-button link type="primary" :icon="EditPen" size="small" @click="editRow(row)" title="编辑" />
          <el-button link type="success" :icon="Check" size="small" :disabled="row.status === 'approved'" @click="approveRow(row)" title="通过" />
          <el-button link type="danger" :icon="Close" size="small" :disabled="row.status === 'rejected'" @click="rejectRow(row)" title="驳回" />
        </div>
      </template>
    </el-table-column>
  </el-table>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;

.relation-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-weight: 600;
  color: $color-primary;
  background: $color-primary-soft;
  border-radius: $radius-pill;
  padding: 1px 8px;
  font-size: 12px;

  &__arrow {
    font-size: 11px;
    opacity: 0.7;
  }
}

.rel-desc {
  color: $color-text-regular;
  font-size: 12px;
  line-height: 1.4;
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
  padding: 1px 6px;
  border-radius: 4px;
  &.status-pending { color: $color-warning; background: rgba($color-warning, 0.1); }
  &.status-approved { color: $color-success; background: rgba($color-success, 0.1); }
  &.status-rejected { color: $color-text-secondary; background: rgba($color-text-secondary, 0.1); }
  &.status-modified { color: $color-primary; background: rgba($color-primary, 0.1); }
}

.row-actions {
  display: flex;
  align-items: center;
  flex-wrap: nowrap;
  white-space: nowrap;

  :deep(.el-button) {
    padding: 4px 6px;
    font-size: $font-size-help;
  }
}
</style>
