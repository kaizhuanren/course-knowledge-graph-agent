<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Document } from '@element-plus/icons-vue'
import ConfidenceBar from './ConfidenceBar.vue'
import type { EvidenceOut } from '@/types/api'
import { getDocumentAssetContent } from '@/api/document'

const props = defineProps<{
  evidence: EvidenceOut[]
  documents?: Array<{ id: number; file_name: string }>
  title?: string
  description?: string
}>()

interface GroupedEvidence {
  documentId: number
  fileName: string
  items: EvidenceOut[]
}

const grouped = computed<GroupedEvidence[]>(() => {
  const map = new Map<number, GroupedEvidence>()
  for (const ev of props.evidence) {
    const key = ev.document_id
    if (!map.has(key)) {
      const fileName =
        props.documents?.find((d) => d.id === ev.document_id)?.file_name || `文档 #${ev.document_id}`
      map.set(key, { documentId: key, fileName, items: [] })
    }
    map.get(key)!.items.push(ev)
  }
  return [...map.values()]
})

const assetUrls = ref<Record<number, string>>({})

watch(
  () => props.evidence,
  async (items) => {
    const ids = [...new Set(items.map((item) => item.asset_id).filter((id): id is number => Boolean(id)))]
    await Promise.all(
      ids.map(async (id) => {
        if (assetUrls.value[id]) return
        const blob = await getDocumentAssetContent(id)
        assetUrls.value[id] = window.URL.createObjectURL(blob)
      }),
    )
  },
  { immediate: true },
)

onBeforeUnmount(() => Object.values(assetUrls.value).forEach((url) => window.URL.revokeObjectURL(url)))
</script>

<template>
  <div class="evidence-drawer">
    <div v-if="title || description" class="evidence-drawer__head">
      <div v-if="title" class="evidence-drawer__title">{{ title }}</div>
      <div v-if="description" class="evidence-drawer__description">{{ description }}</div>
    </div>

    <el-empty v-if="!evidence.length" description="暂无证据" />

    <section
      v-for="group in grouped"
      :key="group.documentId"
      class="evidence-drawer__group"
    >
      <header class="evidence-drawer__source">
        <el-icon><Document /></el-icon>
        <span>{{ group.fileName }}</span>
        <span class="evidence-drawer__count">{{ group.items.length }} 条</span>
      </header>
      <div v-for="ev in group.items" :key="ev.id" class="evidence-drawer__item">
        <div class="evidence-source">
          {{ ev.chunk_code || `Chunk #${ev.chunk_id}` }}
          <template v-if="ev.page_number"> · 第 {{ ev.page_number }} 页</template>
          <template v-if="ev.slide_number"> · 第 {{ ev.slide_number }} 张</template>
          · 置信度
          <ConfidenceBar :value="ev.confidence" />
        </div>
        <img
          v-if="ev.asset_id && assetUrls[ev.asset_id]"
          :src="assetUrls[ev.asset_id]"
          class="evidence-image"
          alt="证据图片"
        />
        <blockquote class="evidence-quote">{{ ev.quote }}</blockquote>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use "../styles/variables.scss" as *;


.evidence-drawer {
  &__head {
    margin-bottom: 16px;
  }
  &__title {
    font-size: $font-size-section-title;
    font-weight: 600;
    color: $color-text-primary;
  }
  &__description {
    margin-top: 4px;
    color: $color-text-secondary;
    line-height: 1.6;
  }
  &__group {
    margin-bottom: 16px;
  }
  &__source {
    display: flex;
    align-items: center;
    gap: 6px;
    font-weight: 500;
    color: $color-text-regular;
    margin-bottom: 6px;
  }
  &__count {
    color: $color-text-secondary;
    font-weight: 400;
    font-size: $font-size-help;
  }
  &__item {
    margin-bottom: 8px;
  }
}

.evidence-image {
  display: block;
  max-width: 100%;
  max-height: 320px;
  object-fit: contain;
  margin: 8px 0;
  border: 1px solid $color-border-light;
  border-radius: $radius-md;
}
</style>
