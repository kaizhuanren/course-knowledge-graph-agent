import { http } from './request'
import type { ChunkOut, DocumentAssetOut, DocumentElementOut, DocumentOut, ParseResult } from '@/types/api'

export function listDocuments(courseId: number) {
  return http.get<DocumentOut[]>(`/courses/${courseId}/documents`)
}

export function uploadDocument(courseId: number, file: File) {
  const fd = new FormData()
  fd.append('file', file)
  return http.post<DocumentOut>(`/courses/${courseId}/documents/upload`, fd, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function deleteDocument(documentId: number) {
  return http.delete<{ message: string }>(`/documents/${documentId}`)
}

export function parseDocument(documentId: number, enableVision = false, visionConfigId?: number | null) {
  return http.post<ParseResult>(`/documents/${documentId}/parse`, null, {
    params: {
      enable_vision: enableVision,
      ...(visionConfigId ? { vision_config_id: visionConfigId } : {}),
    },
  })
}

export function listDocumentElements(documentId: number) {
  return http.get<DocumentElementOut[]>(`/documents/${documentId}/elements`)
}

export function listDocumentAssets(documentId: number) {
  return http.get<DocumentAssetOut[]>(`/documents/${documentId}/assets`)
}

export function getDocumentAssetContent(assetId: number) {
  return http.get<Blob>(`/document-assets/${assetId}/content`, { responseType: 'blob' })
}

export function getChunks(documentId: number) {
  return http.get<ChunkOut[]>(`/documents/${documentId}/chunks`)
}

export function getChunk(chunkId: number) {
  return http.get<ChunkOut>(`/document-chunks/${chunkId}`)
}
