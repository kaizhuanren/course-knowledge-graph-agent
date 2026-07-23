<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, MagicStick, CopyDocument, ChatLineRound } from '@element-plus/icons-vue'
import KnowledgePointTable from '@/components/KnowledgePointTable.vue'
import EvidenceDrawer from '@/components/EvidenceDrawer.vue'
import TeacherAgent from '@/components/TeacherAgent.vue'
import { useGraphStore } from '@/stores/graph'
import { useDocumentStore } from '@/stores/document'
import * as graphApi from '@/api/graph'
import type { DuplicateCandidate, EvidenceOut, KnowledgePointOut } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()
const docStore = useDocumentStore()

const keyword = ref('')
const status = ref('')
const confidenceMin = ref(0)
// 置信度分组：auto=自动通过 (status=approved) / recommend=建议复核 (pending, conf>=0.6) / required=强制复核 (pending, conf<0.6)
type ConfidenceGroup = 'auto' | 'recommend' | 'required' | 'all' | 'merged'
const confidenceGroup = ref<ConfidenceGroup>('all')

const LOW_CONF_THRESHOLD = 0.6

const selection = ref<KnowledgePointOut[]>([])

const drawerVisible = ref(false)
const drawerEvidence = ref<EvidenceOut[]>([])
const drawerKp = ref<KnowledgePointOut | null>(null)
const drawerLoading = ref(false)

const editVisible = ref(false)
interface EditForm {
  id?: number
  name?: string
  normalized_name?: string
  definition?: string | null
  difficulty?: number
  importance?: string
  confidence?: number
  status?: string
  chapter_id?: number | null
  aliases?: string[]
}
const editForm = ref<EditForm>({})
const duplicateVisible = ref(false)
const duplicateLoading = ref(false)
const duplicateCandidates = ref<DuplicateCandidate[]>([])

const evidenceMap = ref<Record<number, EvidenceOut[]>>({})
const agentDrawerVisible = ref(false)
async function onAgentGraphChanged() {
  await reload()
  ElMessage.success('图谱已更新')
}
const chapterMap = computed<Record<number, string>>(() => {
  const map: Record<number, string> = {}
  for (const ch of graphStore.chapters) map[ch.id] = ch.title
  return map
})

async function reload() {
  await graphStore.fetchKnowledgePoints(courseId.value, {
    status: status.value || undefined,
    keyword: keyword.value || undefined,
  })
  // 只为前 30 条 KP 加载证据（其余显示"—"，需要时再点开抽屉）
  const list = graphStore.knowledgePoints
  const toLoad = list.filter((k) => !evidenceMap.value[k.id]).slice(0, 30)
  await Promise.all(
    toLoad.map(async (k) => {
      try {
        const ev = await graphApi.getKnowledgePointEvidence(k.id)
        evidenceMap.value[k.id] = ev
      } catch {
        evidenceMap.value[k.id] = []
      }
    }),
  )
}

onMounted(async () => {
  await Promise.all([
    docStore.fetchDocuments(courseId.value),
    graphStore.fetchChapters(courseId.value),
    reload(),
  ])
  if (route.query.duplicates === '1') await openDuplicates()
})

watch([status, keyword], () => reload())

function filterByConfidence(list: KnowledgePointOut[]) {
  let result = list
  if (confidenceMin.value) {
    result = result.filter((k) => k.confidence >= confidenceMin.value)
  }
  if (confidenceGroup.value === 'auto') {
    result = result.filter((k) => k.status === 'approved')
  } else if (confidenceGroup.value === 'recommend') {
    result = result.filter((k) => k.status === 'pending' && k.confidence >= LOW_CONF_THRESHOLD)
  } else if (confidenceGroup.value === 'required') {
    result = result.filter((k) => k.status === 'pending' && k.confidence < LOW_CONF_THRESHOLD)
  } else if (confidenceGroup.value === 'merged') {
    result = result.filter((k) => k.status === 'merged')
  }
  return result
}

const filteredList = computed(() => filterByConfidence(graphStore.knowledgePoints))

// 各分组统计
const groupStats = computed(() => {
  const list = graphStore.knowledgePoints
  return {
    auto: list.filter((k) => k.status === 'approved').length,
    recommend: list.filter((k) => k.status === 'pending' && k.confidence >= LOW_CONF_THRESHOLD).length,
    required: list.filter((k) => k.status === 'pending' && k.confidence < LOW_CONF_THRESHOLD).length,
    merged: list.filter((k) => k.status === 'merged').length,
    rejected: list.filter((k) => k.status === 'rejected').length,
  }
})

function onSelection(rows: KnowledgePointOut[]) {
  selection.value = rows
}

async function viewEvidence(kp: KnowledgePointOut) {
  drawerKp.value = kp
  drawerVisible.value = true
  drawerLoading.value = true
  try {
    const evidence = await graphApi.getKnowledgePointEvidence(kp.id)
    evidenceMap.value[kp.id] = evidence
    drawerEvidence.value = evidence
  } finally {
    drawerLoading.value = false
  }
}

async function openDuplicates() {
  duplicateVisible.value = true
  duplicateLoading.value = true
  try {
    duplicateCandidates.value = await graphApi.listDuplicateCandidates(
      courseId.value,
      graphStore.activeVersionId,
    )
  } finally {
    duplicateLoading.value = false
  }
}

async function mergeCandidate(candidate: DuplicateCandidate, master: 'left' | 'right') {
  const masterPoint = candidate[master]
  const duplicate = master === 'left' ? candidate.right : candidate.left
  await ElMessageBox.confirm(
    `将「${duplicate.name}」合并到「${masterPoint.name}」，关系和证据会转移，是否继续？`,
    '合并知识点',
    { type: 'warning' },
  )
  await graphApi.mergeKnowledgePoints(masterPoint.id, [duplicate.id])
  ElMessage.success('知识点已合并')
  await Promise.all([reload(), openDuplicates()])
}

async function mergeCandidateRow(row: unknown, master: 'left' | 'right') {
  await mergeCandidate(row as DuplicateCandidate, master)
}

function startEdit(kp: KnowledgePointOut) {
  editForm.value = { ...kp, aliases: JSON.parse(kp.aliases_json || '[]') }
  editVisible.value = true
}

async function saveEdit() {
  if (!editForm.value.id) return
  const aliases = Array.isArray(editForm.value.aliases) ? editForm.value.aliases : []
  await graphApi.updateKnowledgePoint(editForm.value.id, {
    name: editForm.value.name,
    definition: editForm.value.definition ?? undefined,
    difficulty: editForm.value.difficulty,
    importance: editForm.value.importance,
    confidence: editForm.value.confidence,
    status: editForm.value.status,
    chapter_id: editForm.value.chapter_id ?? undefined,
    aliases,
  })
  ElMessage.success('已保存')
  editVisible.value = false
  await reload()
}

async function approve(kp: KnowledgePointOut) {
  await graphApi.approveKnowledgePoint(kp.id)
  ElMessage.success(`已通过：${kp.name}`)
  await reload()
}

async function reject(kp: KnowledgePointOut) {
  await graphApi.rejectKnowledgePoint(kp.id)
  ElMessage.info(`已驳回：${kp.name}`)
  await reload()
}

async function batchApprove() {
  const candidates = selection.value.filter(
    (k) => k.status === 'pending' && k.confidence >= 0.8,
  )
  if (!candidates.length) {
    ElMessage.warning('所选项中无满足 高置信度且待审核 的知识点')
    return
  }
  await ElMessageBox.confirm(
    `将批量通过 ${candidates.length} 个高置信度知识点，是否继续？`,
    '批量通过',
    { type: 'warning' },
  )
  const res = await graphApi.batchApproveKnowledgePoints(candidates.map((c) => c.id))
  ElMessage.success(`已通过 ${res.approved} 个`)
  await reload()
}
</script>

<template>
  <div class="kp-page">
    <section class="section">
      <div class="filter-row">
        <el-input
          v-model="keyword"
          placeholder="搜索知识点名称"
          :prefix-icon="Search"
          clearable
          style="width: 240px"
        />
        <el-select v-model="status" placeholder="状态" clearable style="width: 140px">
          <el-option label="待审核" value="pending" />
          <el-option label="已通过" value="approved" />
          <el-option label="已驳回" value="rejected" />
          <el-option label="已修改" value="modified" />
        </el-select>
        <div class="confidence-filter">
          <span class="muted">最低置信度</span>
          <el-slider v-model="confidenceMin" :max="1" :step="0.05" style="width: 160px" />
        </div>
        <div class="filter-row__summary">
          共 <strong class="numeric">{{ filteredList.length }}</strong> 项
          · 已选 <strong class="numeric">{{ selection.length }}</strong> 项
        </div>
        <el-button
          :icon="MagicStick"
          type="primary"
          plain
          class="filter-row__action"
          :disabled="!selection.length"
          @click="batchApprove"
        >
          批量通过高置信度
        </el-button>
        <el-button :icon="CopyDocument" @click="openDuplicates">疑似重复</el-button>
        <el-button :icon="ChatLineRound" type="primary" @click="agentDrawerVisible = true">
          AI 调整助手
        </el-button>
      </div>

      <div class="confidence-tabs">
        <button
          v-for="tab in [
            { key: 'all', label: '全部', tone: 'neutral', count: graphStore.knowledgePoints.length },
            { key: 'auto', label: '已自动通过', tone: 'success', count: groupStats.auto, hint: '≥ 阈值自动过' },
            { key: 'recommend', label: '建议复核', tone: 'warning', count: groupStats.recommend, hint: `≥ ${(LOW_CONF_THRESHOLD*100).toFixed(0)}% 但 < 阈值` },
            { key: 'required', label: '强制复核', tone: 'danger', count: groupStats.required, hint: `< ${(LOW_CONF_THRESHOLD*100).toFixed(0)}% 必看` },
            { key: 'merged', label: '已合并', tone: 'merged', count: groupStats.merged, hint: 'LLM 去重合并掉' },
          ]"
          :key="tab.key"
          class="confidence-tab"
          :class="[`is-${tab.tone}`, { 'is-active': confidenceGroup === tab.key }]"
          @click="confidenceGroup = tab.key as ConfidenceGroup"
        >
          <span class="confidence-tab__label">{{ tab.label }}</span>
          <span class="confidence-tab__count">{{ tab.count }}</span>
          <span v-if="tab.hint" class="confidence-tab__hint">{{ tab.hint }}</span>
        </button>
      </div>

      <div class="kp-table">
        <KnowledgePointTable
          :data="filteredList"
          :documents="docStore.documents"
          :evidence-map="evidenceMap"
          :chapter-map="chapterMap"
          :loading="graphStore.knowledgePoints.length === 0 && docStore.loading"
          @view-evidence="viewEvidence"
          @edit="startEdit"
          @approve="approve"
          @reject="reject"
          @selection-change="onSelection"
        />
      </div>

      <el-empty v-if="!filteredList.length" description="暂无知识点" />
    </section>

    <el-drawer
      v-model="drawerVisible"
      :title="`证据 · ${drawerKp?.name || ''}`"
      size="540px"
    >
      <EvidenceDrawer
        v-if="drawerKp"
        :evidence="drawerEvidence"
        :documents="docStore.documents"
        :title="drawerKp.name"
        :description="drawerKp.definition || ''"
      />
      <el-empty v-else-if="!drawerLoading" description="暂无证据" />
    </el-drawer>

    <el-dialog v-model="editVisible" title="编辑知识点" width="540px">
      <el-form label-width="92px">
        <el-form-item label="名称">
          <el-input v-model="editForm.name" />
        </el-form-item>
        <el-form-item label="定义">
          <el-input v-model="editForm.definition" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="难度">
          <el-rate v-model="editForm.difficulty" :max="5" />
        </el-form-item>
        <el-form-item label="重要性">
          <el-radio-group v-model="editForm.importance">
            <el-radio-button value="low">低</el-radio-button>
            <el-radio-button value="medium">中</el-radio-button>
            <el-radio-button value="high">高</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="置信度">
          <el-slider v-model="editForm.confidence" :max="1" :step="0.01" />
        </el-form-item>
        <el-form-item label="别名">
          <el-select
            v-model="editForm.aliases"
            multiple
            filterable
            allow-create
            default-first-option
            placeholder="按回车添加"
            style="width: 100%"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="duplicateVisible" title="疑似重复知识点" width="760px">
      <el-table :data="duplicateCandidates" v-loading="duplicateLoading" stripe>
        <el-table-column label="候选 A" min-width="160">
          <template #default="{ row }">{{ row.left.name }}</template>
        </el-table-column>
        <el-table-column label="候选 B" min-width="160">
          <template #default="{ row }">{{ row.right.name }}</template>
        </el-table-column>
        <el-table-column label="相似度" width="100">
          <template #default="{ row }">{{ Math.round(row.score * 100) }}%</template>
        </el-table-column>
        <el-table-column label="操作" width="210" align="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="mergeCandidateRow(row, 'left')">合并到 A</el-button>
            <el-button link type="primary" @click="mergeCandidateRow(row, 'right')">合并到 B</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!duplicateLoading && !duplicateCandidates.length" description="未发现疑似重复知识点" />
    </el-dialog>

    <el-drawer
      v-model="agentDrawerVisible"
      title="AI 调整助手"
      direction="rtl"
      size="640px"
      :destroy-on-close="false"
    >
      <template #header>
        <div class="agent-drawer-header">
          <el-icon><ChatLineRound /></el-icon>
          <span>AI 调整助手</span>
          <el-tag size="small" type="info">自然语言调整图谱</el-tag>
        </div>
      </template>
      <TeacherAgent
        :course-id="courseId"
        @graph-changed="onAgentGraphChanged"
      />
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;

.confidence-tabs {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.confidence-tab {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 8px 14px;
  border-radius: $radius-md;
  border: 1px solid $color-border-light;
  background: $color-bg-surface;
  color: $color-text-secondary;
  cursor: pointer;
  transition: all $motion-fast $ease-standard;
  font-size: 13px;

  &:hover {
    border-color: $color-primary;
    color: $color-text-primary;
  }

  &.is-active {
    border-color: $color-primary;
    background: $color-primary-soft;
    color: $color-primary;
  }

  &.is-success.is-active {
    border-color: $color-success;
    background: rgba($color-success, 0.1);
    color: $color-success;
  }
  &.is-warning.is-active {
    border-color: $color-warning;
    background: rgba($color-warning, 0.1);
    color: $color-warning;
  }
  &.is-danger.is-active {
    border-color: $color-danger;
    background: rgba($color-danger, 0.1);
    color: $color-danger;
  }
  &.is-merged.is-active {
    border-color: $color-text-placeholder;
    background: rgba($color-text-placeholder, 0.08);
    color: $color-text-secondary;
  }

  &__count {
    font-weight: 700;
    font-size: 14px;
  }
  &__hint {
    font-size: 11px;
    color: $color-text-placeholder;
  }
}


.filter-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;

  &__summary {
    color: $color-text-secondary;
    font-size: $font-size-help;
    margin-left: auto;

    strong { color: $color-text-strong; }
  }

  &__action {
    margin-left: 8px;
  }
}

.confidence-filter {
  display: flex;
  align-items: center;
  gap: 8px;
}

.kp-table {
  min-height: 480px;
}

.agent-drawer-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
}
</style>
