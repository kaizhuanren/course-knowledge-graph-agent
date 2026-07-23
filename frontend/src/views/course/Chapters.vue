<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Plus, Refresh, Check, Close, ChatLineRound } from '@element-plus/icons-vue'
import StatusTag from '@/components/StatusTag.vue'
import TeacherAgent from '@/components/TeacherAgent.vue'
import { useGraphStore } from '@/stores/graph'
import * as graphApi from '@/api/graph'
import type { ChapterOut } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()

onMounted(async () => {
  await graphStore.fetchChapters(courseId.value)
})

const LOW_CONF_THRESHOLD = 0.7

const stats = computed(() => {
  const list = graphStore.chapters
  return {
    total: list.length,
    auto: list.filter((c) => c.status === 'approved').length,
    pending_high: list.filter((c) => c.status === 'pending' && (c.confidence ?? 0) >= LOW_CONF_THRESHOLD).length,
    pending_low: list.filter((c) => c.status === 'pending' && (c.confidence ?? 0) < LOW_CONF_THRESHOLD).length,
    rejected: list.filter((c) => c.status === 'rejected').length,
  }
})

const treeData = computed(() => {
  const list = graphStore.chapters
  const map = new Map<number, ChapterOut & { children?: ChapterOut[] }>()
  list.forEach((c) => map.set(c.id, { ...c, children: [] }))
  const roots: (ChapterOut & { children?: ChapterOut[] })[] = []
  map.forEach((node) => {
    if (node.parent_id && map.has(node.parent_id)) {
      map.get(node.parent_id)!.children!.push(node)
    } else {
      roots.push(node)
    }
  })
  return roots
})

const drawerVisible = ref(false)
const editForm = ref<Partial<ChapterOut>>({})

function startCreate() {
  editForm.value = { title: '', level: 1, order_index: 0, status: 'pending' }
  drawerVisible.value = true
}

function startEdit(node: ChapterOut) {
  editForm.value = { ...node }
  drawerVisible.value = true
}

async function save() {
  if (!editForm.value.title) {
    ElMessage.warning('请输入章节标题')
    return
  }
  const versionId = graphStore.activeVersionId ?? 0
  if (editForm.value.id) {
    await graphApi.updateChapter(editForm.value.id, editForm.value)
  } else {
    await graphApi.createChapter(courseId.value, {
      version_id: versionId,
      title: editForm.value.title,
      level: editForm.value.level ?? 1,
      parent_id: editForm.value.parent_id ?? null,
      order_index: editForm.value.order_index ?? 0,
    })
  }
  ElMessage.success('已保存')
  drawerVisible.value = false
  await graphStore.fetchChapters(courseId.value)
}

async function approve(node: ChapterOut) {
  await graphApi.approveChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}

async function reject(node: ChapterOut) {
  await graphApi.rejectChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}

async function remove(node: ChapterOut) {
  await graphApi.deleteChapter(node.id)
  await graphStore.fetchChapters(courseId.value)
}

async function approveAllAuto() {
  const list = graphStore.chapters.filter(
    (c) => c.status === 'pending' && (c.confidence ?? 0) >= LOW_CONF_THRESHOLD,
  )
  if (!list.length) {
    ElMessage.info('没有需要审批的高置信度章节')
    return
  }
  await Promise.all(list.map((c) => graphApi.approveChapter(c.id)))
  ElMessage.success(`已批量通过 ${list.length} 个高置信度章节`)
  await graphStore.fetchChapters(courseId.value)
}

const agentDrawerVisible = ref(false)
async function onAgentGraphChanged() {
  await graphStore.fetchChapters(courseId.value)
  ElMessage.success('章节已更新')
}
</script>

<template>
  <div class="chapters-page">
    <section class="section">
      <div class="section__title">
        章节结构
        <div class="flex-gap">
          <el-button :icon="Refresh" @click="graphStore.fetchChapters(courseId)">刷新</el-button>
          <el-button type="primary" :icon="Plus" @click="startCreate">新建章节</el-button>
          <el-button :icon="ChatLineRound" type="primary" plain @click="agentDrawerVisible = true">
            AI 章节助手
          </el-button>
        </div>
      </div>

      <div class="chapter-stats">
        <div class="stat-card is-success">
          <div class="stat-card__label">AI 已自动通过</div>
          <div class="stat-card__count">{{ stats.auto }}</div>
          <div class="stat-card__hint">≥ {{ (LOW_CONF_THRESHOLD * 100).toFixed(0) }}% 阈值</div>
        </div>
        <div class="stat-card is-warning">
          <div class="stat-card__label">建议复核</div>
          <div class="stat-card__count">{{ stats.pending_high }}</div>
          <div class="stat-card__hint">可批量通过</div>
          <el-button
            v-if="stats.pending_high > 0"
            type="success"
            size="small"
            plain
            class="stat-card__action"
            @click="approveAllAuto"
          >
            全部接受
          </el-button>
        </div>
        <div class="stat-card is-danger">
          <div class="stat-card__label">强制复核</div>
          <div class="stat-card__count">{{ stats.pending_low }}</div>
          <div class="stat-card__hint">极低置信度，需逐个判断</div>
        </div>
        <div class="stat-card is-muted">
          <div class="stat-card__label">总计</div>
          <div class="stat-card__count">{{ stats.total }}</div>
        </div>
      </div>
    </section>

    <section v-if="stats.pending_high > 0 || stats.pending_low > 0" class="section">
      <div class="section__title">
        待你确认（{{ stats.pending_high + stats.pending_low }}）
      </div>
      <el-tree
        :data="treeData.filter((n) => n.status === 'pending')"
        node-key="id"
        :props="{ label: 'title', children: 'children' }"
        default-expand-all
        class="chapter-tree"
      >
        <template #default="{ node, data }">
          <div class="chapter-tree__row">
            <div class="chapter-tree__title">
              <span>{{ data.title }}</span>
              <span class="muted">{{ data.chapter_code }} · L{{ data.level }}</span>
              <el-tag size="small" :type="(data.confidence ?? 0) >= LOW_CONF_THRESHOLD ? 'warning' : 'danger'">
                conf {{ ((data.confidence ?? 0) * 100).toFixed(0) }}%
              </el-tag>
            </div>
            <div class="chapter-tree__actions">
              <el-button link type="success" size="small" @click="approve(data)">
                <el-icon><Check /></el-icon>接受
              </el-button>
              <el-button link type="danger" size="small" @click="reject(data)">
                <el-icon><Close /></el-icon>驳回
              </el-button>
              <el-button link type="primary" size="small" @click="startEdit(data)">编辑</el-button>
            </div>
          </div>
        </template>
      </el-tree>
      <el-empty v-if="!stats.pending_high && !stats.pending_low" description="全部章节已通过" />
    </section>

    <section class="section">
      <div class="section__title">
        已通过的章节 ({{ stats.auto }})
      </div>
      <el-tree
        :data="treeData.filter((n) => n.status === 'approved')"
        node-key="id"
        :props="{ label: 'title', children: 'children' }"
        default-expand-all
        class="chapter-tree"
      >
        <template #default="{ node, data }">
          <div class="chapter-tree__row">
            <div class="chapter-tree__title">
              <span>{{ data.title }}</span>
              <span class="muted">{{ data.chapter_code }} · L{{ data.level }}</span>
              <el-tag size="small" type="success">
                conf {{ ((data.confidence ?? 0) * 100).toFixed(0) }}%
              </el-tag>
            </div>
            <div class="chapter-tree__actions">
              <el-button link type="primary" size="small" @click="startEdit(data)">编辑</el-button>
              <el-popconfirm title="删除该章节？" @confirm="remove(data)">
                <template #reference>
                  <el-button link type="danger" size="small">删除</el-button>
                </template>
              </el-popconfirm>
            </div>
          </div>
        </template>
      </el-tree>
      <el-empty v-if="!stats.auto" description="暂无已通过的章节" />
    </section>

    <el-drawer v-model="drawerVisible" :title="editForm.id ? '编辑章节' : '新建章节'" size="420px">
      <el-form label-width="92px">
        <el-form-item label="标题">
          <el-input v-model="editForm.title" />
        </el-form-item>
        <el-form-item label="层级">
          <el-input-number v-model="editForm.level" :min="1" :max="6" />
        </el-form-item>
        <el-form-item label="父章节">
          <el-select v-model="editForm.parent_id" clearable placeholder="无（顶级章节）" style="width: 100%">
            <el-option
              v-for="c in graphStore.chapters"
              :key="c.id"
              :value="c.id"
              :label="c.title"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="editForm.order_index" :min="0" :step="1" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-drawer>

    <el-drawer
      v-model="agentDrawerVisible"
      title="AI 章节助手"
      direction="rtl"
      size="640px"
    >
      <TeacherAgent
        :course-id="courseId"
        @graph-changed="onAgentGraphChanged"
      />
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.chapter-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 12px 14px;
  border-radius: $radius-md;
  border: 1px solid $color-border-light;
  background: $color-bg-surface;
  display: flex;
  flex-direction: column;
  gap: 4px;

  &__label { font-size: 12px; color: $color-text-secondary; }
  &__count { font-size: 24px; font-weight: 700; line-height: 1.2; }
  &__hint  { font-size: 11px; color: $color-text-placeholder; }
  &__action { margin-top: 4px; align-self: flex-start; }

  &.is-success { border-color: rgba($color-success, 0.3); background: rgba($color-success, 0.06); }
  &.is-success &__count { color: $color-success; }
  &.is-warning { border-color: rgba($color-warning, 0.3); background: rgba($color-warning, 0.06); }
  &.is-warning &__count { color: $color-warning; }
  &.is-danger { border-color: rgba($color-danger, 0.3); background: rgba($color-danger, 0.06); }
  &.is-danger &__count { color: $color-danger; }
  &.is-muted &__count { color: $color-text-primary; }
}

.chapter-tree {
  &__row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    width: 100%;
  }

  &__title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
  }

  &__actions {
    display: flex;
    align-items: center;
    gap: 6px;
  }
}
</style>