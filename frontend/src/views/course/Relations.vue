<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick, Search } from '@element-plus/icons-vue'
import RelationTable from '@/components/RelationTable.vue'
import EvidenceDrawer from '@/components/EvidenceDrawer.vue'
import StatusTag from '@/components/StatusTag.vue'
import { useGraphStore } from '@/stores/graph'
import { useDocumentStore } from '@/stores/document'
import * as graphApi from '@/api/graph'
import { RELATION_LABEL } from '@/utils/constants'
import type { EvidenceOut, RelationOut, RelationType } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()
const docStore = useDocumentStore()

const status = ref('')
const relationType = ref<RelationType | ''>('')
const keyword = ref('')
const selection = ref<RelationOut[]>([])

// 置信度分组（同 KP）
type ConfidenceGroup = 'auto' | 'recommend' | 'required' | 'all'
const confidenceGroup = ref<ConfidenceGroup>('all')
const LOW_CONF_THRESHOLD = 0.6

const drawerVisible = ref(false)
const drawerEvidence = ref<EvidenceOut[]>([])
const drawerRel = ref<RelationOut | null>(null)
const drawerLoading = ref(false)

const editVisible = ref(false)
const editForm = ref<Partial<RelationOut>>({})

const evidenceMap = ref<Record<number, EvidenceOut[]>>({})

async function reload() {
  await graphStore.fetchRelations(courseId.value, {
    status: status.value || undefined,
  })
  // 只为前 30 条关系加载证据（其余显示"—"，需要时再点开抽屉）
  const list = graphStore.relations
  const toLoad = list.filter((r) => !evidenceMap.value[r.id]).slice(0, 30)
  await Promise.all(
    toLoad.map(async (r) => {
      try {
        const ev = await graphApi.getRelationEvidence(r.id)
        evidenceMap.value[r.id] = ev
      } catch {
        evidenceMap.value[r.id] = []
      }
    }),
  )
}

onMounted(async () => {
  await Promise.all([docStore.fetchDocuments(courseId.value), reload()])
})

watch(status, () => reload())

const filteredList = computed(() => {
  let result = graphStore.relations.filter((r) => {
    const matchType = !relationType.value || r.relation_type === relationType.value
    const matchKw =
      !keyword.value ||
      r.source_code.includes(keyword.value) ||
      r.target_code.includes(keyword.value)
    return matchType && matchKw
  })
  if (confidenceGroup.value === 'auto') {
    result = result.filter((r) => r.status === 'approved')
  } else if (confidenceGroup.value === 'recommend') {
    result = result.filter((r) => r.status === 'pending' && r.confidence >= LOW_CONF_THRESHOLD)
  } else if (confidenceGroup.value === 'required') {
    result = result.filter((r) => r.status === 'pending' && r.confidence < LOW_CONF_THRESHOLD)
  }
  return result
})

const groupStats = computed(() => {
  const list = graphStore.relations
  return {
    auto: list.filter((r) => r.status === 'approved').length,
    recommend: list.filter((r) => r.status === 'pending' && r.confidence >= LOW_CONF_THRESHOLD).length,
    required: list.filter((r) => r.status === 'pending' && r.confidence < LOW_CONF_THRESHOLD).length,
  }
})

function onSelection(rows: RelationOut[]) {
  selection.value = rows
}

async function viewEvidence(rel: RelationOut) {
  drawerRel.value = rel
  drawerVisible.value = true
  drawerLoading.value = true
  try {
    const evidence = await graphApi.getRelationEvidence(rel.id)
    evidenceMap.value[rel.id] = evidence
    drawerEvidence.value = evidence
  } finally {
    drawerLoading.value = false
  }
}

function startEdit(rel: RelationOut) {
  editForm.value = { ...rel }
  editVisible.value = true
}

async function saveEdit() {
  if (!editForm.value.id) return
  await graphApi.updateRelation(editForm.value.id, {
    relation_type: editForm.value.relation_type,
    description: editForm.value.description ?? undefined,
    confidence: editForm.value.confidence,
    status: editForm.value.status,
  })
  ElMessage.success('已保存')
  editVisible.value = false
  await reload()
}

async function approve(rel: RelationOut) {
  await graphApi.approveRelation(rel.id)
  ElMessage.success('已通过')
  await reload()
}

async function reject(rel: RelationOut) {
  await graphApi.rejectRelation(rel.id)
  ElMessage.info('已驳回')
  await reload()
}

async function reverse(rel: RelationOut) {
  await ElMessageBox.confirm(
    `将反转关系方向：${rel.source_code} → ${rel.target_code} 变成 ${rel.target_code} → ${rel.source_code}？`,
    '反转关系',
    { type: 'warning' },
  )
  await graphApi.reverseRelation(rel.id)
  ElMessage.success('已反转')
  await reload()
}

async function batchApprove() {
  const candidates = selection.value.filter(
    (r) => r.status === 'pending' && r.confidence >= 0.8,
  )
  if (!candidates.length) {
    ElMessage.warning('所选项中无满足 高置信度且待审核 的关系')
    return
  }
  await ElMessageBox.confirm(`将批量通过 ${candidates.length} 条关系，是否继续？`, '批量通过', {
    type: 'warning',
  })
  for (const rel of candidates) {
    await graphApi.approveRelation(rel.id)
  }
  ElMessage.success(`已通过 ${candidates.length} 条`)
  await reload()
}
</script>

<template>
  <div class="rel-page">
    <section class="section">
      <div class="filter-row">
        <el-input
          v-model="keyword"
          placeholder="搜索源 / 目标知识点"
          :prefix-icon="Search"
          clearable
          style="width: 240px"
        />
        <el-select v-model="relationType" placeholder="关系类型" clearable style="width: 160px">
          <el-option v-for="(label, key) in RELATION_LABEL" :key="key" :value="key" :label="label" />
        </el-select>
        <el-select v-model="status" placeholder="状态" clearable style="width: 140px">
          <el-option label="待审核" value="pending" />
          <el-option label="已通过" value="approved" />
          <el-option label="已驳回" value="rejected" />
          <el-option label="已修改" value="modified" />
        </el-select>
        <div class="filter-row__summary">
          共 <strong class="numeric">{{ filteredList.length }}</strong> 条
          · 已选 <strong class="numeric">{{ selection.length }}</strong> 条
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
      </div>

      <div class="rel-table">
        <div class="confidence-tabs">
          <button
            v-for="tab in [
              { key: 'all', label: '全部', tone: 'neutral', count: graphStore.relations.length },
              { key: 'auto', label: '已自动通过', tone: 'success', count: groupStats.auto, hint: '≥ 阈值自动过' },
              { key: 'recommend', label: '建议复核', tone: 'warning', count: groupStats.recommend, hint: `≥ ${(LOW_CONF_THRESHOLD*100).toFixed(0)}% 但 < 阈值` },
              { key: 'required', label: '强制复核', tone: 'danger', count: groupStats.required, hint: `< ${(LOW_CONF_THRESHOLD*100).toFixed(0)}% 必看` },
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

        <RelationTable
          :data="filteredList"
          :documents="docStore.documents"
          :evidence-map="evidenceMap"
          @view-evidence="viewEvidence"
          @edit="startEdit"
          @reverse="reverse"
          @approve="approve"
          @reject="reject"
          @selection-change="onSelection"
        />
      </div>

      <el-empty v-if="!filteredList.length" description="暂无关系数据" />
    </section>

    <el-drawer
      v-model="drawerVisible"
      :title="`关系 · ${drawerRel?.source_code || ''} → ${drawerRel?.target_code || ''}`"
      size="560px"
    >
      <template v-if="drawerRel">
        <div class="rel-summary">
          <div class="rel-summary__row">
            <span class="muted">源</span>
            <strong>{{ drawerRel.source_code }}</strong>
            <span class="muted">→</span>
            <strong>{{ drawerRel.target_code }}</strong>
            <span class="muted">目标</span>
          </div>
          <div class="rel-summary__row">
            <span class="muted">类型</span>
            <el-tag size="small" type="primary">
              {{ RELATION_LABEL[drawerRel.relation_type as RelationType] || drawerRel.relation_type }}
            </el-tag>
            <span class="muted">状态</span>
            <StatusTag :status="drawerRel.status" />
          </div>
          <p class="rel-summary__desc">{{ drawerRel.description || '暂无方向解释' }}</p>
        </div>
        <EvidenceDrawer
          :evidence="drawerEvidence"
          :documents="docStore.documents"
          title="证据"
        />
      </template>
    </el-drawer>

    <el-dialog v-model="editVisible" title="编辑关系" width="520px">
      <el-form label-width="92px">
        <el-form-item label="关系类型">
          <el-select v-model="editForm.relation_type" style="width: 100%">
            <el-option v-for="(label, key) in RELATION_LABEL" :key="key" :value="key" :label="label" />
          </el-select>
        </el-form-item>
        <el-form-item label="置信度">
          <el-slider v-model="editForm.confidence" :max="1" :step="0.01" />
        </el-form-item>
        <el-form-item label="方向解释">
          <el-input v-model="editForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>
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
  gap: 12px;
  margin-bottom: 12px;
  align-items: center;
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

.rel-table {
  min-height: 480px;
}

.rel-summary {
  background: $color-bg-soft;
  border-radius: $radius-md;
  padding: 12px 14px;
  margin-bottom: 16px;

  &__row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
    font-size: 13px;
  }
  &__desc {
    margin: 6px 0 0;
    color: $color-text-regular;
    line-height: 1.6;
  }
}
</style>
