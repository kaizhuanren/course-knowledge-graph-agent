import { http } from './request'
import type { ExportJobOut, ExportRequest } from '@/types/api'

export function createExport(courseId: number, payload: ExportRequest) {
  return http.post<ExportJobOut>(`/courses/${courseId}/exports`, payload)
}

export function listExports(courseId: number) {
  return http.get<ExportJobOut[]>(`/courses/${courseId}/exports`)
}

export function exportDownloadUrl(exportId: number) {
  const base = (import.meta.env.VITE_API_BASE || '') + '/api'
  const token = localStorage.getItem('access_token') || ''
  return {
    url: `${base}/exports/${exportId}/download?token=${encodeURIComponent(token)}`,
  }
}
