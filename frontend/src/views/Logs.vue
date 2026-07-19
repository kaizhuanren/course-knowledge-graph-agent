<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import * as logApi from '@/api/log'
import { formatDate } from '@/utils/format'
import { STATUS_TAG_TYPE } from '@/utils/constants'
import type { AuditLogOut, CallLogOut } from '@/types/api'

const tab = ref<'call' | 'audit'>('call')
const callLogs = ref<CallLogOut[]>([])
const auditLogs = ref<AuditLogOut[]>([])
const loading = ref(false)

const statusFilter = ref<string>('')
const modelFilter = ref<string>('')

onMounted(refresh)

async function refresh() {
  loading.value = true
  try {
    const [calls, audits] = await Promise.all([logApi.callLogs(), logApi.auditLogs()])
    callLogs.value = calls
    auditLogs.value = audits
  } finally {
    loading.value = false
  }
}

const filteredCalls = computed(() =>
  callLogs.value.filter(
    (c) =>
      (!statusFilter.value || c.status === statusFilter.value) &&
      (!modelFilter.value || (c.model_name || '').includes(modelFilter.value)),
  ),
)
</script>

<template>
  <div class="page">
    <header class="page__header">
      <div>
        <div class="page__title">日志</div>
        <div class="page__subtitle">查看模型调用与系统审计日志，定位失败原因</div>
      </div>
      <div class="page__actions">
        <el-button @click="refresh">刷新</el-button>
      </div>
    </header>

    <section class="section">
      <el-tabs v-model="tab">
        <el-tab-pane label="调用日志" name="call">
          <div class="filter-row">
            <el-select v-model="statusFilter" placeholder="状态" clearable style="width: 140px">
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
            </el-select>
            <el-input
              v-model="modelFilter"
              placeholder="按模型名过滤"
              clearable
              style="width: 220px"
            />
          </div>
          <el-table :data="filteredCalls" stripe v-loading="loading">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="module_name" label="模块" width="120" />
            <el-table-column prop="model_name" label="模型" width="180" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag
                  :type="STATUS_TAG_TYPE[row.status === 'success' ? 'approved' : row.status]"
                  size="small"
                  effect="plain"
                >
                  {{ row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="耗时" width="120">
              <template #default="{ row }">{{ row.latency_ms ?? '-' }} ms</template>
            </el-table-column>
            <el-table-column prop="error_message" label="错误" min-width="200" show-overflow-tooltip />
            <el-table-column label="任务" width="100">
              <template #default="{ row }">{{ row.task_id ?? '-' }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!filteredCalls.length" description="暂无调用日志" />
        </el-tab-pane>
        <el-tab-pane label="审计日志" name="audit">
          <el-table :data="auditLogs" stripe v-loading="loading">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="user_id" label="用户" width="100" />
            <el-table-column prop="course_id" label="课程" width="100" />
            <el-table-column prop="entity_type" label="对象类型" width="120" />
            <el-table-column prop="entity_id" label="对象 ID" width="100" />
            <el-table-column prop="action" label="动作" min-width="200" />
          </el-table>
          <el-empty v-if="!auditLogs.length" description="暂无审计日志" />
        </el-tab-pane>
      </el-tabs>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.filter-row {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
}
</style>
