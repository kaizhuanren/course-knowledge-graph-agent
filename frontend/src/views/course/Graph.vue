<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import GraphTree from '@/components/GraphTree.vue'
import GraphCanvas from '@/components/GraphCanvas.vue'
import EvidenceDrawer from '@/components/EvidenceDrawer.vue'
import ConfidenceBar from '@/components/ConfidenceBar.vue'
import StatusTag from '@/components/StatusTag.vue'
import { useGraphStore } from '@/stores/graph'
import { useDocumentStore } from '@/stores/document'
import { RELATION_LABEL } from '@/utils/constants'
import * as graphApi from '@/api/graph'
import type { EvidenceOut, GraphNode } from '@/types/api'

const route = useRoute()
const courseId = computed(() => Number(route.params.courseId))
const graphStore = useGraphStore()
const docStore = useDocumentStore()

const keyword = ref('')
const statusFilter = ref<string[]>([])
const relationTypes = ref<string[]>([])
const selectedNode = ref<GraphNode | null>(null)
const drawerVisible = ref(false)
const drawerEvidence = ref<EvidenceOut[]>([])
const viewMode = ref<'tree' | 'graph'>('graph')

async function load() {
  await Promise.all([
    graphStore.fetchGraph(courseId.value),
    docStore.fetchDocuments(courseId.value),
  ])
}

onMounted(load)
watch(courseId, load)

async function selectNode(node: GraphNode) {
  selectedNode.value = node
  drawerVisible.value = true
  drawerEvidence.value = node.type === 'KnowledgePoint'
    ? await graphApi.getKnowledgePointEvidence(node.db_id)
    : []
}
</script>

<template>
  <div class="graph-page">
    <section class="section graph-filters">
      <el-radio-group v-model="viewMode" class="view-switch">
        <el-radio-button value="graph">关系图谱</el-radio-button>
        <el-radio-button value="tree">树状视图</el-radio-button>
      </el-radio-group>
      <el-input
        v-model="keyword"
        placeholder="搜索知识点"
        :prefix-icon="Search"
        clearable
        style="width: 240px"
      />
      <el-select v-model="statusFilter" multiple collapse-tags collapse-tags-tooltip
        placeholder="状态" style="width: 180px" clearable>
        <el-option label="待审核" value="pending" />
        <el-option label="已通过" value="approved" />
        <el-option label="已驳回" value="rejected" />
        <el-option label="已修改" value="modified" />
      </el-select>
      <el-checkbox-group v-model="relationTypes">
        <el-checkbox v-for="(label, key) in RELATION_LABEL" :key="key" :value="key">
          {{ label }}
        </el-checkbox>
      </el-checkbox-group>
    </section>

    <section class="section graph-canvas-wrap">
      <GraphCanvas
        v-if="viewMode === 'graph'"
        :nodes="graphStore.graph?.nodes || []"
        :edges="graphStore.graph?.edges || []"
        :relation-types="relationTypes"
        @select-node="selectNode"
      />
      <GraphTree
        v-else
        :nodes="graphStore.graph?.nodes || []"
        :edges="(graphStore.graph?.edges || []) as any"
        :status-filter="statusFilter"
        :relation-types="relationTypes"
        :keyword="keyword"
        @select-node="selectNode"
      />
    </section>

    <el-drawer v-model="drawerVisible" :title="selectedNode?.label || '节点详情'" size="480px">
      <template v-if="selectedNode">
        <div class="node-meta">
          <div class="node-meta__row">
            <span class="muted">类型</span>
            <el-tag size="small" effect="plain">{{ selectedNode.type }}</el-tag>
            <span class="muted">状态</span>
            <StatusTag :status="selectedNode.status" />
          </div>
          <div v-if="selectedNode.confidence != null" class="node-meta__row">
            <span class="muted">置信度</span>
            <ConfidenceBar :value="selectedNode.confidence" />
          </div>
        </div>
        <EvidenceDrawer
          :evidence="drawerEvidence"
          :documents="docStore.documents"
          description="来源证据可定位到原文页面、幻灯片或图片区域。"
        />
      </template>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
@use "../../styles/variables.scss" as *;


.graph-filters {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}

.view-switch {
  margin-right: 4px;
}

.graph-canvas-wrap {
  height: calc(100vh - 360px);
  min-height: 520px;
}

.node-meta {
  background: $color-bg-soft;
  border-radius: $radius-md;
  padding: 12px 14px;
  margin-bottom: 16px;

  &__row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
  }
}
</style>
