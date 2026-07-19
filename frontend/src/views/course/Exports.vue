<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Download } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useGraphStore } from '@/stores/graph'
import * as exportApi from '@/api/export'
import { formatDate } from '@/utils/format'
import type { ExportJobOut } from '@/types/api'

const route = useRoute()
const courseId = ref(Number(route.params.courseId))
const graphStore = useGraphStore()

const versionId = ref<number | null>(null)
const format = ref<'json' | 'csv' | 'cypher'>('json')
const includePending = ref(false)
const includeEvidence = ref(true)
const submitting = ref(false)
const jobs = ref<ExportJobOut[]>([])

onMounted(async () => {
  await graphStore.fetchVersions(courseId.value)
  versionId.value = graphStore.versions[0]?.id ?? null
  await refresh()
})

async function refresh() {
  jobs.value = await exportApi.listExports(courseId.value)
}

async function generate() {
  if (!versionId.value) {
    ElMessage.warning('请选择版本')
    return
  }
  submitting.value = true
  try {
    await exportApi.createExport(courseId.value, {
      version_id: versionId.value,
      format: format.value,
      include_pending: includePending.value,
      include_evidence: includeEvidence.value,
    })
    ElMessage.success('导出任务已生成')
    await refresh()
  } finally {
    submitting.value = false
  }
}

function download(job: ExportJobOut) {
  const base = import.meta.env.VITE_API_BASE || window.location.origin
  const token = localStorage.getItem('access_token') || ''
  const url = `${base}/api/exports/${job.id}/download?token=${encodeURIComponent(token)}`
  const a = document.createElement('a')
  a.href = url
  a.download = job.file_path?.split('/').pop() || `export-${job.id}.${job.format}`
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

function downloadRow(row: unknown) {
  download(row as ExportJobOut)
}
</script>

<template>
  <div class="exports-page">
    <section class="section">
      <div class="section__title">生成导出</div>
      <el-form label-width="120px">
        <el-form-item label="版本">
          <el-select v-model="versionId" style="width: 320px">
            <el-option
              v-for="v in graphStore.versions"
              :key="v.id"
              :value="v.id"
              :label="`${v.version_code} · ${v.version_name}`"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="格式">
          <el-radio-group v-model="format">
            <el-radio-button value="json">JSON</el-radio-button>
            <el-radio-button value="csv">CSV</el-radio-button>
            <el-radio-button value="cypher">Cypher</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="内容选项">
          <el-checkbox v-model="includeEvidence">包含证据</el-checkbox>
          <el-checkbox v-model="includePending">包含待审核数据</el-checkbox>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="submitting" :icon="Download" @click="generate">
            生成导出文件
          </el-button>
        </el-form-item>
      </el-form>
    </section>

    <section class="section">
      <div class="section__title">导出历史</div>
      <el-table :data="jobs" stripe>
        <el-table-column label="时间" width="200">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column prop="format" label="格式" width="100" />
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column prop="file_path" label="文件路径" min-width="280" show-overflow-tooltip />
        <el-table-column label="操作" width="120" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="downloadRow(row)">下载</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!jobs.length" description="暂无导出记录" />
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;

</style>
