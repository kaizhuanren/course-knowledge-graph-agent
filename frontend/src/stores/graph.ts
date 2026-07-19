import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as graphApi from '@/api/graph'
import type {
  ChapterOut,
  GraphOut,
  GraphVersionOut,
  KnowledgePointOut,
  QualityReportOut,
  RelationOut,
} from '@/types/api'

export const useGraphStore = defineStore('graph', () => {
  const chapters = ref<ChapterOut[]>([])
  const knowledgePoints = ref<KnowledgePointOut[]>([])
  const relations = ref<RelationOut[]>([])
  const versions = ref<GraphVersionOut[]>([])
  const graph = ref<GraphOut | null>(null)
  const quality = ref<QualityReportOut | null>(null)
  const activeVersionId = ref<number | null>(null)

  function setActiveVersion(id: number | null) {
    activeVersionId.value = id
  }

  async function fetchChapters(courseId: number, versionId?: number | null) {
    chapters.value = await graphApi.listChapters(courseId, versionId ?? activeVersionId.value)
    return chapters.value
  }

  async function fetchKnowledgePoints(
    courseId: number,
    params: { status?: string; keyword?: string } = {},
  ) {
    knowledgePoints.value = await graphApi.listKnowledgePoints(courseId, {
      version_id: activeVersionId.value,
      ...params,
    })
    return knowledgePoints.value
  }

  async function fetchRelations(courseId: number, params: { status?: string } = {}) {
    relations.value = await graphApi.listRelations(courseId, {
      version_id: activeVersionId.value,
      ...params,
    })
    return relations.value
  }

  async function fetchGraph(courseId: number) {
    graph.value = await graphApi.getGraph(courseId, activeVersionId.value)
    return graph.value
  }

  async function fetchQuality(courseId: number) {
    const data = await graphApi.qualityReport(courseId, activeVersionId.value)
    quality.value = { ...data.report, issues: data.issues }
    return data
  }

  async function fetchVersions(courseId: number) {
    versions.value = await graphApi.listVersions(courseId)
    return versions.value
  }

  function clear() {
    chapters.value = []
    knowledgePoints.value = []
    relations.value = []
    versions.value = []
    graph.value = null
    quality.value = null
    activeVersionId.value = null
  }

  return {
    chapters,
    knowledgePoints,
    relations,
    versions,
    graph,
    quality,
    activeVersionId,
    setActiveVersion,
    fetchChapters,
    fetchKnowledgePoints,
    fetchRelations,
    fetchGraph,
    fetchQuality,
    fetchVersions,
    clear,
  }
})
