<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { GraphChart } from 'echarts/charts'
import {
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  ToolboxComponent,
} from 'echarts/components'
import VChart from 'vue-echarts'
import type { GraphEdge, GraphNode } from '@/types/api'

use([CanvasRenderer, GraphChart, TitleComponent, TooltipComponent, LegendComponent, ToolboxComponent])

const props = defineProps<{
  nodes: GraphNode[]
  edges: GraphEdge[]
  relationTypes?: string[]
}>()

const emit = defineEmits<{
  (e: 'select-node', node: GraphNode): void
}>()

const statusColor: Record<string, string> = {
  approved: '#16a34a',
  published: '#16a34a',
  pending: '#f97316',
  rejected: '#94a3b8',
  modified: '#2d6cdf',
  failed: '#ef4444',
}

const layout = ref<'force' | 'circular'>('force')

const typeFilter = computed(() => new Set(props.relationTypes ?? []))

const filteredEdges = computed(() =>
  props.edges.filter(
    (e) => typeFilter.value.size === 0 || typeFilter.value.has(e.type),
  ),
)

const option = computed(() => ({
  tooltip: {
    backgroundColor: 'rgba(20, 25, 38, 0.92)',
    borderWidth: 0,
    textStyle: { color: '#fff', fontSize: 12 },
    padding: [8, 12],
    formatter: (params: { dataType: string; data: GraphNode | GraphEdge }) => {
      if (params.dataType === 'node') {
        const n = params.data as GraphNode
        return `<div style="font-weight:600">${n.label}</div>
          <div style="margin-top:4px;opacity:0.7">类型：${n.type} · 状态：${n.status}</div>
          ${n.confidence != null ? `<div style="margin-top:2px;opacity:0.7">置信度：${Math.round(n.confidence * 100)}%</div>` : ''}`
      }
      const e = params.data as GraphEdge
      return `<div style="font-weight:600">${e.source} → ${e.target}</div>
        <div style="margin-top:4px;opacity:0.7">类型：${e.type} · 状态：${e.status}</div>
        ${e.confidence != null ? `<div style="margin-top:2px;opacity:0.7">置信度：${Math.round(e.confidence * 100)}%</div>` : ''}`
    },
  },
  legend: {
    data: [...new Set(filteredEdges.value.map((e) => e.type))],
    top: 8,
    left: 'center',
    textStyle: { color: '#525a68', fontSize: 12 },
    icon: 'roundRect',
    itemWidth: 12,
    itemHeight: 8,
  },
  toolbox: {
    right: 12,
    iconStyle: { borderColor: '#86909c' },
    emphasis: { iconStyle: { borderColor: '#2d6cdf' } },
    feature: {
      saveAsImage: { name: 'graph', title: '保存为图片', pixelRatio: 2 },
    },
  },
  animationDurationUpdate: 600,
  animationEasingUpdate: 'cubicInOut' as const,
  series: [
    {
      type: 'graph',
      layout: layout.value,
      force: {
        repulsion: 220,
        edgeLength: [60, 120],
        gravity: 0.06,
        friction: 0.18,
      },
      roam: true,
      draggable: true,
      symbolSize: (value: number, params: { dataType: string; data: GraphNode }) => {
        if (params.dataType !== 'node') return 24
        return params.data.type === 'chapter' ? 30 : 38
      },
      label: {
        show: true,
        position: 'right',
        fontSize: 12,
        color: '#1f2329',
        fontWeight: 500,
        backgroundColor: 'rgba(255, 255, 255, 0.95)',
        borderColor: 'rgba(15, 21, 37, 0.1)',
        borderWidth: 1,
        padding: [4, 8],
        borderRadius: 4,
        textBorderColor: 'transparent',
        textShadowColor: 'transparent',
        distance: 8,
        formatter: '{b}',
      },
      edgeSymbol: ['none', 'arrow'],
      edgeSymbolSize: [4, 8],
      data: props.nodes.map((n) => ({
        ...n,
        name: n.label,
        itemStyle: {
          color: statusColor[n.status] || '#2d6cdf',
          borderColor: '#ffffff',
          borderWidth: 2,
          shadowBlur: 8,
          shadowColor: 'rgba(15, 21, 37, 0.18)',
        },
        symbolSize: n.type === 'chapter' ? 30 : 38,
      })),
      links: filteredEdges.value.map((e) => ({
        ...e,
        lineStyle: {
          color: e.status === 'approved' ? 'rgba(22, 163, 74, 0.55)' : 'rgba(122, 133, 149, 0.55)',
          width: 1.5,
          curveness: 0.05,
        },
        symbol: ['none', 'arrow'],
        symbolSize: [4, 8],
      })),
      emphasis: {
        focus: 'adjacency',
        label: { fontWeight: 700, fontSize: 13 },
        lineStyle: { width: 2.5 },
      },
    },
  ],
}))

const chartRef = ref<InstanceType<typeof VChart> | null>(null)

function onClick(params: any) {
  if (params.dataType === 'node' && params.data) {
    emit('select-node', params.data as GraphNode)
  }
}

onMounted(() => {
  watch(
    () => [props.nodes, props.edges, props.relationTypes],
    () => {
      chartRef.value?.resize()
    },
  )
})
</script>

<template>
  <div class="graph-canvas">
    <div class="graph-canvas__toolbar">
      <el-radio-group v-model="layout" size="small">
        <el-radio-button value="force">力导向</el-radio-button>
        <el-radio-button value="circular">环形</el-radio-button>
      </el-radio-group>
      <span class="graph-canvas__hint">提示：拖动节点可调整布局，点击节点查看详情</span>
    </div>
    <v-chart
      ref="chartRef"
      :option="option"
      autoresize
      class="graph-canvas__chart"
      @click="onClick"
    />
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.graph-canvas {
  position: relative;
  height: 100%;
  min-height: 540px;

  &__toolbar {
    position: absolute;
    top: 12px;
    left: 12px;
    z-index: 2;
    display: flex;
    align-items: center;
    gap: 12px;
  }

  &__hint {
    font-size: $font-size-help;
    color: $color-text-secondary;
  }

  &__chart {
    width: 100%;
    height: 100%;
    min-height: 540px;
  }
}
</style>
