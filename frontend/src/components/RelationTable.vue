<script setup lang="ts">
import { ref } from 'vue'
import ConfidenceBar from './ConfidenceBar.vue'
import StatusTag from './StatusTag.vue'
import {
  View,
  EditPen,
  Refresh,
  Check,
  Close,
} from '@element-plus/icons-vue'
import { RELATION_LABEL } from '@/utils/constants'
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
</script>

<template>
  <el-table
    :data="data"
    :loading="loading"
    stripe
    row-key="id"
    @selection-change="onSelection"
  >
    <el-table-column type="selection" width="40" />
    <el-table-column label="源知识点" prop="source_code" min-width="130" show-overflow-tooltip />
    <el-table-column label="关系" width="100" align="center">
      <template #default="{ row }">
        <div class="relation-pill">
          <span class="relation-pill__arrow">→</span>
          <span class="relation-pill__type">
            {{ RELATION_LABEL[row.relation_type as RelationType] || row.relation_type }}
          </span>
        </div>
      </template>
    </el-table-column>
    <el-table-column label="目标知识点" prop="target_code" min-width="130" show-overflow-tooltip />
    <el-table-column label="方向解释" min-width="160" show-overflow-tooltip>
      <template #default="{ row }">
        <span class="rel-desc">{{ row.description || '—' }}</span>
      </template>
    </el-table-column>
    <el-table-column label="置信度" width="130">
      <template #default="{ row }">
        <ConfidenceBar :value="row.confidence" />
      </template>
    </el-table-column>
    <el-table-column label="证据" width="68">
      <template #default="{ row }">
        <el-tag
          :type="evidenceCount(row.id) > 0 ? 'success' : 'warning'"
          size="small"
          effect="plain"
        >
          {{ evidenceCount(row.id) || '无' }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column label="状态" width="96">
      <template #default="{ row }">
        <StatusTag :status="row.status as RelationStatus" />
      </template>
    </el-table-column>
    <el-table-column label="操作" width="180" fixed="right">
      <template #default="{ row }">
        <div class="row-actions">
          <el-tooltip content="查看证据" placement="top">
            <el-button link type="primary" :icon="View" size="small" @click="viewEvidence(row)" />
          </el-tooltip>
          <el-tooltip content="反转方向" placement="top">
            <el-button link type="primary" :icon="Refresh" size="small" @click="reverseRow(row)" />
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


.relation-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-weight: 600;
  color: $color-primary;
  background: $color-primary-soft;
  border-radius: $radius-pill;
  padding: 2px 10px;
  font-size: 12px;

  &__arrow {
    font-size: 11px;
    opacity: 0.7;
  }
}

.rel-desc {
  color: $color-text-regular;
  font-size: $font-size-body;
  line-height: 1.5;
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
