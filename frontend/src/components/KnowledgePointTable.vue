<script setup lang="ts">
import { computed, ref } from 'vue'
import ConfidenceBar from './ConfidenceBar.vue'
import StatusTag from './StatusTag.vue'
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

const chapterTitle = (id?: number | null) => {
  if (!id) return '未归属'
  return props.chapterMap?.[id] || `章节 #${id}`
}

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

function evidenceHint(id: number) {
  const n = evidenceCount(id)
  return n > 0 ? `${n} 条` : '无证据'
}

const difficultyToStars = (d: number) => d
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
    <el-table-column prop="name" label="知识点" min-width="200" show-overflow-tooltip>
      <template #default="{ row }">
        <div class="kp-cell">
          <span class="kp-name">{{ row.name }}</span>
          <span class="kp-code">{{ row.kp_code }}</span>
        </div>
      </template>
    </el-table-column>
    <el-table-column label="章节" min-width="140" show-overflow-tooltip>
      <template #default="{ row }">
        <span class="muted">{{ chapterTitle(row.chapter_id) }}</span>
      </template>
    </el-table-column>
    <el-table-column label="难度" width="92">
      <template #default="{ row }">
        <el-rate
          :model-value="difficultyToStars(row.difficulty)"
          disabled
          :max="5"
          :show-text="false"
        />
      </template>
    </el-table-column>
    <el-table-column label="重要性" width="86">
      <template #default="{ row }">
        <el-tag :type="importanceType(row.importance)" size="small" effect="plain">
          {{ IMPORTANCE_LABEL[row.importance] || row.importance }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column label="置信度" width="150">
      <template #default="{ row }">
        <ConfidenceBar :value="row.confidence" />
      </template>
    </el-table-column>
    <el-table-column label="证据" width="82">
      <template #default="{ row }">
        <el-tag
          :type="evidenceCount(row.id) > 0 ? 'success' : 'warning'"
          size="small"
          effect="plain"
        >
          {{ evidenceHint(row.id) }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column label="状态" width="92">
      <template #default="{ row }">
        <StatusTag :status="row.status as KpStatus" />
      </template>
    </el-table-column>
    <el-table-column label="操作" width="180" fixed="right">
      <template #default="{ row }">
        <div class="row-actions">
          <el-tooltip content="查看证据" placement="top">
            <el-button link type="primary" :icon="View" size="small" @click="viewEvidence(row)" />
          </el-tooltip>
          <el-tooltip content="编辑" placement="top">
            <el-button link type="primary" :icon="EditPen" size="small" @click="editRow(row)" />
          </el-tooltip>
          <el-tooltip content="通过" placement="top">
            <el-button
              link
              type="success"
              :icon="Check"
              size="small"
              :disabled="row.status === 'approved'"
              @click="approveRow(row)"
            />
          </el-tooltip>
          <el-tooltip content="驳回" placement="top">
            <el-button
              link
              type="danger"
              :icon="Close"
              size="small"
              :disabled="row.status === 'rejected'"
              @click="rejectRow(row)"
            />
          </el-tooltip>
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
