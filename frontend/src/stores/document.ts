import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as documentApi from '@/api/document'
import type { ChunkOut, DocumentOut } from '@/types/api'

export const useDocumentStore = defineStore('document', () => {
  const documents = ref<DocumentOut[]>([])
  const chunks = ref<Record<number, ChunkOut[]>>({})
  const loading = ref(false)

  async function fetchDocuments(courseId: number) {
    loading.value = true
    try {
      documents.value = await documentApi.listDocuments(courseId)
    } finally {
      loading.value = false
    }
  }

  async function upload(courseId: number, file: File) {
    const doc = await documentApi.uploadDocument(courseId, file)
    documents.value.unshift(doc)
    return doc
  }

  async function remove(documentId: number) {
    await documentApi.deleteDocument(documentId)
    documents.value = documents.value.filter((d) => d.id !== documentId)
    delete chunks.value[documentId]
  }

  async function parse(documentId: number, enableVision = false, visionConfigId?: number | null) {
    const result = await documentApi.parseDocument(documentId, enableVision, visionConfigId)
    const idx = documents.value.findIndex((d) => d.id === documentId)
    if (idx > -1) documents.value[idx] = result.document
    return result
  }

  async function fetchChunks(documentId: number, force = false) {
    if (!force && chunks.value[documentId]) return chunks.value[documentId]
    const data = await documentApi.getChunks(documentId)
    chunks.value[documentId] = data
    return data
  }

  function clear() {
    documents.value = []
    chunks.value = {}
  }

  return { documents, chunks, loading, fetchDocuments, upload, remove, parse, fetchChunks, clear }
})
