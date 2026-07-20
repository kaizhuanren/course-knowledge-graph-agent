<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Document as DocIcon, Refresh, Search, View } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import { useDocumentStore } from '@/stores/document'
import { formatBytes, formatDate } from '@/utils/format'
import type { ChunkOut, DocumentOut } from '@/types/api'

const route = useRoute()
const docStore = useDocumentStore()
const courseId = computed(() => Number(route.params.courseId))

const drawerVisible = ref(false)
const drawerChunks = ref<ChunkOut[]>([])
const drawerDoc = ref<DocumentOut | null>(null)
const drawerLoading = ref(false)
const drawerKeyword = ref('')
const enableVision = ref(false)

onMounted(() => docStore.fetchDocuments(courseId.value))

const accepted = '.pdf,.pptx,.docx,.txt,.md,.png,.jpg,.jpeg,.webp'

async function handleUpload(options: { file: File }) {
  try {
    const doc = await docStore.upload(courseId.value, options.file)
    ElMessage.success(`已上传：${doc.file_name}，开始解析...`)
    try {
      const r = await docStore.parse(doc.id, enableVision.value)
      ElMessage.success(`解析完成，共 ${r.chunk_count} 个 chunk`)
    } catch {
      /* parse errors will surface in the status column */
    }
  } catch {
    /* interceptor already showed error */
  }
}

async function parseDoc(doc: DocumentOut) {
  try {
    const r = await docStore.parse(doc.id, enableVision.value)
    ElMessage.success(`解析完成，共 ${r.chunk_count} 个 chunk`)
  } catch {
    /* noop */
  }
}

async function removeDoc(doc: DocumentOut) {
  await ElMessageBox.confirm(`确认删除文档「${doc.file_name}」？`, '删除', { type: 'warning' })
  await docStore.remove(doc.id)
  ElMessage.success('已删除')
}

async function openChunks(doc: DocumentOut) {
  drawerDoc.value = doc
  drawerVisible.value = true
  drawerLoading.value = true
  try {
    drawerChunks.value = await docStore.fetchChunks(doc.id, true)
  } finally {
    drawerLoading.value = false
  }
}

async function parseRow(row: unknown) {
  await parseDoc(row as DocumentOut)
}

async function removeRow(row: unknown) {
  await removeDoc(row as DocumentOut)
}

async function openChunksRow(row: unknown) {
  await openChunks(row as DocumentOut)
}

const filteredChunks = computed(() => {
  if (!drawerKeyword.value) return drawerChunks.value
  const kw = drawerKeyword.value.toLowerCase()
  return drawerChunks.value.filter(
    (c) =>
      c.text.toLowerCase().includes(kw) ||
      (c.chapter_title || '').toLowerCase().includes(kw),
  )
})
</script>

<template>
  <div class="documents-page">
    <section class="section">
      <div class="section__title">
        上传课程资料
        <span class="help-text">支持 PDF / PPTX / DOCX / TXT / MD / PNG / JPG / WEBP，单文件 ≤ 100MB</span>
        <el-switch
          v-model="enableVision"
          inline-prompt
          active-text="视觉增强"
          inactive-text="原生解析"
          style="margin-left: auto"
        />
      </div>
      <el-upload
        drag
        :http-request="handleUpload"
        :show-file-list="false"
        :accept="accepted"
        multiple
        class="documents-upload"
      >
        <el-icon class="documents-upload__icon"><DocIcon /></el-icon>
        <div class="documents-upload__text">点击或拖拽文件到此处上传</div>
        <div class="help-text">视觉增强仅发送抽取出的图片区域，并需要已配置视觉模型</div>
      </el-upload>
    </section>

    <section class="section">
      <div class="section__title">
        文档列表
        <span class="help-text">{{ docStore.documents.length }} 个文件</span>
      </div>
      <el-table :data="docStore.documents" v-loading="docStore.loading" stripe>
        <el-table-column label="文件" min-width="240">
          <template #default="{ row }">
            <div class="doc-cell">
              <el-icon class="doc-cell__icon"><DocIcon /></el-icon>
              <div>
                <div class="doc-cell__name">{{ row.file_name }}</div>
                <div class="doc-cell__hash">{{ row.file_sha256.slice(0, 16) }}…</div>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="file_type" label="类型" width="90" />
        <el-table-column label="大小" width="100">
          <template #default="{ row }">{{ formatBytes(row.file_size) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <StatusTag :status="row.parse_status" />
          </template>
        </el-table-column>
        <el-table-column label="Chunk" width="90">
          <template #default="{ row }">{{ row.chunk_count || '-' }}</template>
        </el-table-column>
        <el-table-column label="上传时间" width="170">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="openChunksRow(row)">预览</el-button>
            <el-button link type="primary" :icon="Refresh" @click="parseRow(row)">重新解析</el-button>
            <el-button link type="danger" :icon="Delete" @click="removeRow(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!docStore.documents.length" description="暂无文档，请上传后启动构建" />
    </section>

    <el-drawer v-model="drawerVisible" :title="`Chunk 预览 · ${drawerDoc?.file_name || ''}`" size="640px">
      <el-input
        v-model="drawerKeyword"
        placeholder="搜索章节或正文"
        :prefix-icon="Search"
        clearable
        style="margin-bottom: 12px"
      />
      <div v-loading="drawerLoading" class="chunk-list">
        <article v-for="c in filteredChunks" :key="c.id" class="chunk-item">
          <header class="chunk-item__head">
            <span class="chunk-item__code">{{ c.chunk_code }}</span>
            <span v-if="c.chapter_title" class="chunk-item__chapter">{{ c.chapter_title }}</span>
            <span v-if="c.page_number" class="chunk-item__page">第 {{ c.page_number }} 页</span>
            <span v-if="c.slide_number" class="chunk-item__page">第 {{ c.slide_number }} 张</span>
            <el-tag size="small" effect="plain" type="info">{{ c.embedding_status }}</el-tag>
          </header>
          <pre class="chunk-item__text">{{ c.text }}</pre>
        </article>
        <el-empty v-if="!filteredChunks.length" description="无匹配的 chunk" />
      </div>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.documents-upload {
  :deep(.el-upload-dragger) {
    padding: 32px;
  }

  &__icon {
    font-size: 32px;
    color: $color-primary;
  }

  &__text {
    margin: 8px 0 4px;
    font-weight: 500;
  }
}

.doc-cell {
  display: flex;
  gap: 8px;
  align-items: center;

  &__icon {
    color: $color-primary;
    font-size: 20px;
  }
  &__name {
    font-weight: 500;
  }
  &__hash {
    font-size: 11px;
    color: $color-text-secondary;
  }
}

.chunk-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.chunk-item {
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
  padding: 12px 14px;

  &__head {
    display: flex;
    align-items: center;
    gap: 8px;
    color: $color-text-secondary;
    font-size: $font-size-help;
    margin-bottom: 6px;
  }
  &__code {
    font-family: monospace;
  }
  &__chapter {
    color: $color-text-regular;
  }

  &__text {
    margin: 0;
    white-space: pre-wrap;
    line-height: 1.7;
    color: $color-text-primary;
    font-family: inherit;
  }
}
</style>
