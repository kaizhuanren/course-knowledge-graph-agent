<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowRight } from '@element-plus/icons-vue'
import type { GraphNode } from '@/types/api'

interface RelationEdge {
  id: string
  db_id: number
  source: string
  target: string
  type: string
  status: string
  confidence: number
  description?: string
}

interface ChapterNode extends GraphNode {
  children: GraphNode[]
  expanded: boolean
}

const props = defineProps<{
  nodes: GraphNode[]
  edges: RelationEdge[]
  statusFilter?: string[]
  relationTypes?: string[]
  keyword?: string
}>()

const emit = defineEmits<{
  (e: 'select-node', node: GraphNode): void
  (e: 'select-relation', rel: RelationEdge): void
}>()

// 默认全部展开
const expandedChapters = ref<Set<string>>(new Set())

const filteredNodes = computed(() => {
  if (!props.nodes) return []
  let result = props.nodes
  if (props.statusFilter && props.statusFilter.length) {
    result = result.filter((n) => props.statusFilter!.includes(n.status))
  }
  if (props.keyword) {
    const kw = props.keyword.toLowerCase()
    result = result.filter((n) => n.label.toLowerCase().includes(kw))
  }
  return result
})

// 章节树
const chapterTree = computed<ChapterNode[]>(() => {
  const chapters = filteredNodes.value.filter((n) => n.type === 'Chapter')
  const kps = filteredNodes.value.filter((n) => n.type === 'KnowledgePoint')
  return chapters.map((ch) => ({
    ...ch,
    children: kps,  // 暂不过滤 chapter_id(节点无该字段),全部展示
    expanded: expandedChapters.value.has(ch.id),
  })).sort((a, b) => a.db_id - b.db_id)
})

const filteredEdges = computed(() => {
  if (!props.edges) return []
  const types = new Set(props.relationTypes || [])
  let result = props.edges
  if (types.size) {
    result = result.filter((e) => types.has(e.type))
  }
  return result
})

function toggleChapter(id: string) {
  if (expandedChapters.value.has(id)) {
    expandedChapters.value.delete(id)
  } else {
    expandedChapters.value.add(id)
  }
}

function isExpanded(id: string) {
  return expandedChapters.value.has(id)
}

function selectKP(node: GraphNode) {
  emit('select-node', node)
}

function confClass(c: number) {
  if (c >= 0.8) return 'conf-high'
  if (c >= 0.5) return 'conf-mid'
  return 'conf-low'
}

function statusText(s: string) {
  if (s === 'pending') return '待审'
  if (s === 'approved') return '已通过'
  if (s === 'rejected') return '已驳回'
  if (s === 'modified') return '已修改'
  return s
}

function expandAll() {
  props.nodes?.forEach((n) => {
    if (n.type === 'Chapter') expandedChapters.value.add(n.id)
  })
}

function collapseAll() {
  expandedChapters.value.clear()
}
</script>

<template>
  <div class="graph-tree">
    <div class="graph-tree__toolbar">
      <span class="muted">共 {{ filteredNodes.length }} 节点，{{ filteredEdges.length }} 关系</span>
      <el-button text size="small" @click="expandAll">全部展开</el-button>
      <el-button text size="small" @click="collapseAll">全部折叠</el-button>
    </div>

    <div class="graph-tree__body" v-if="chapterTree.length > 0">
      <div v-for="ch in chapterTree" :key="ch.id" class="chapter">
        <div class="chapter__head" @click="toggleChapter(ch.id)">
          <el-icon class="chapter__caret">
            <component :is="isExpanded(ch.id) ? ArrowDown : ArrowRight" />
          </el-icon>
          <span class="chapter__title">{{ ch.label }}</span>
          <span class="chapter__count">{{ ch.children.length }} 个知识点</span>
          <span :class="['status-tag', `status-${ch.status}`]">{{ statusText(ch.status) }}</span>
        </div>

        <div v-show="isExpanded(ch.id)" class="chapter__body">
          <div
            v-for="kp in ch.children"
            :key="kp.id"
            class="kp-node"
            @click="selectKP(kp)"
          >
            <span class="kp-node__name">{{ kp.label }}</span>
            <span :class="['kp-node__conf', confClass(kp.confidence ?? 0)]">
              {{ Math.round((kp.confidence ?? 0) * 100) }}%
            </span>
            <span :class="['status-tag', `status-${kp.status}`]">
              {{ statusText(kp.status) }}
            </span>
          </div>
        </div>
      </div>

      <div v-if="filteredEdges.length" class="relations-section">
        <div class="relations-section__title">
          跨知识点关系 ({{ filteredEdges.length }})
        </div>
        <div class="relations-list">
          <div
            v-for="rel in filteredEdges.slice(0, 50)"
            :key="rel.id"
            class="rel-row"
            @click="emit('select-relation', rel)"
          >
            <code class="rel-row__code">{{ rel.source }}</code>
            <span class="rel-row__type">{{ rel.type }}</span>
            <code class="rel-row__code">{{ rel.target }}</code>
            <span :class="['rel-row__conf', confClass(rel.confidence)]">
              {{ Math.round(rel.confidence * 100) }}%
            </span>
          </div>
          <div v-if="filteredEdges.length > 50" class="muted" style="padding: 6px 16px;">
            还有 {{ filteredEdges.length - 50 }} 条... 用上方筛选缩小范围
          </div>
        </div>
      </div>
    </div>

    <el-empty v-else description="暂无数据" />
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;

.graph-tree {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: $color-bg-surface;
  border-radius: $radius-md;
  overflow: hidden;

  &__toolbar {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 8px 16px;
    border-bottom: 1px solid $color-border-light;
    font-size: $font-size-help;
    color: $color-text-secondary;

    > :first-child { margin-right: auto; }
  }

  &__body {
    flex: 1;
    overflow-y: auto;
    padding: 12px 0;
  }
}

.chapter {
  margin-bottom: 4px;

  &__head {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 16px;
    cursor: pointer;
    user-select: none;
    background: $color-bg-soft;
    font-weight: 500;
    color: $color-text-primary;

    &:hover { background: rgba($color-primary, 0.06); }
  }

  &__caret {
    font-size: 14px;
    color: $color-text-secondary;
  }

  &__title {
    flex: 1;
  }

  &__count {
    font-size: $font-size-help;
    font-weight: 400;
    color: $color-text-placeholder;
  }

  &__body {
    padding: 4px 0 4px 36px;
  }
}

.kp-node {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 5px 16px 5px 24px;
  cursor: pointer;
  font-size: 13px;
  border-left: 2px solid transparent;
  margin-left: 8px;

  &:hover {
    background: rgba($color-primary, 0.04);
    border-left-color: $color-primary;
  }

  &__name {
    flex: 1;
    color: $color-text-regular;
  }

  &__conf {
    font-size: 11px;
    font-weight: 600;
    padding: 0 6px;
    border-radius: 3px;
    &.conf-high { color: $color-success; background: rgba($color-success, 0.1); }
    &.conf-mid  { color: $color-warning; background: rgba($color-warning, 0.1); }
    &.conf-low  { color: $color-text-placeholder; background: rgba($color-text-placeholder, 0.1); }
  }
}

.status-tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 3px;
  &.status-pending   { color: $color-warning; background: rgba($color-warning, 0.1); }
  &.status-approved   { color: $color-success; background: rgba($color-success, 0.1); }
  &.status-rejected   { color: $color-text-secondary; background: rgba($color-text-secondary, 0.1); }
  &.status-modified   { color: $color-primary; background: rgba($color-primary, 0.1); }
}

.relations-section {
  margin-top: 24px;
  border-top: 1px solid $color-border-light;
  padding-top: 12px;

  &__title {
    padding: 0 16px 8px;
    font-weight: 500;
    font-size: 13px;
    color: $color-text-secondary;
  }
}

.relations-list {
  display: flex;
  flex-direction: column;
}

.rel-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 16px 4px 36px;
  cursor: pointer;
  font-size: 12px;
  color: $color-text-regular;

  &:hover { background: rgba($color-primary, 0.04); }

  &__code {
    font-family: $font-family-mono;
    font-size: 11px;
    color: $color-primary;
    background: $color-primary-soft;
    padding: 1px 5px;
    border-radius: 3px;
  }

  &__type {
    color: $color-text-secondary;
    font-style: italic;
  }

  &__conf {
    font-size: 11px;
    font-weight: 600;
    &.conf-high { color: $color-success; }
    &.conf-mid  { color: $color-warning; }
    &.conf-low  { color: $color-text-placeholder; }
  }
}
</style>
