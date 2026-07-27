import { http } from './request'
import type {
  ChapterCreate,
  ChapterOut,
  ChapterUpdate,
  GraphOut,
  GraphVersionOut,
  KnowledgePointCreate,
  KnowledgePointOut,
  KnowledgePointUpdate,
  QualityReportOut,
  EvidenceOut,
  DuplicateCandidate,
  RelationCreate,
  RelationOut,
  RelationUpdate,
} from '@/types/api'

export function listChapters(courseId: number, versionId?: number | null) {
  return http.get<ChapterOut[]>(`/courses/${courseId}/chapters`, {
    params: versionId ? { version_id: versionId } : {},
  })
}

export function createChapter(courseId: number, payload: ChapterCreate) {
  return http.post<ChapterOut>(`/courses/${courseId}/chapters`, payload)
}

export function updateChapter(chapterId: number, payload: ChapterUpdate) {
  return http.put<ChapterOut>(`/chapters/${chapterId}`, payload)
}

export function deleteChapter(chapterId: number) {
  return http.delete<{ message: string }>(`/chapters/${chapterId}`)
}

export function approveChapter(chapterId: number) {
  return http.post<ChapterOut>(`/chapters/${chapterId}/approve`)
}

export function rejectChapter(chapterId: number) {
  return http.post<ChapterOut>(`/chapters/${chapterId}/reject`)
}

export function listKnowledgePoints(
  courseId: number,
  params: { version_id?: number | null; status?: string; keyword?: string } = {},
) {
  return http.get<KnowledgePointOut[]>(`/courses/${courseId}/knowledge-points`, { params })
}

export function createKnowledgePoint(courseId: number, payload: KnowledgePointCreate) {
  return http.post<KnowledgePointOut>(`/courses/${courseId}/knowledge-points`, payload)
}

export function getKnowledgePoint(kpId: number) {
  return http.get<KnowledgePointOut>(`/knowledge-points/${kpId}`)
}

export function getKnowledgePointEvidence(kpId: number) {
  return http.get<EvidenceOut[]>(`/knowledge-points/${kpId}/evidence`)
}

export function listDuplicateCandidates(courseId: number, versionId?: number | null) {
  return http.get<DuplicateCandidate[]>(`/courses/${courseId}/knowledge-points/duplicates`, {
    params: versionId ? { version_id: versionId } : {},
  })
}

export function mergeKnowledgePoints(masterId: number, duplicateIds: number[]) {
  return http.post<KnowledgePointOut>('/knowledge-points/merge', {
    master_id: masterId,
    duplicate_ids: duplicateIds,
  })
}

export function updateKnowledgePoint(kpId: number, payload: KnowledgePointUpdate) {
  return http.put<KnowledgePointOut>(`/knowledge-points/${kpId}`, payload)
}

export function deleteKnowledgePoint(kpId: number) {
  return http.delete<{ message: string }>(`/knowledge-points/${kpId}`)
}

export function approveKnowledgePoint(kpId: number) {
  return http.post<KnowledgePointOut>(`/knowledge-points/${kpId}/approve`)
}

export function rejectKnowledgePoint(kpId: number) {
  return http.post<KnowledgePointOut>(`/knowledge-points/${kpId}/reject`)
}

export function batchApproveKnowledgePoints(ids: number[]) {
  return http.post<{ approved: number }>('/knowledge-points/batch-approve', ids)
}

export function autoRepair(params: {
  course_id: number
  version_id: number
  max_rounds?: number
  target_issue_count?: number
  model_config_id?: number | null
}) {
  const q = new URLSearchParams()
  q.set('version_id', String(params.version_id))
  q.set('max_rounds', String(params.max_rounds ?? 8))
  q.set('target_issue_count', String(params.target_issue_count ?? 9))
  if (params.model_config_id) q.set('model_config_id', String(params.model_config_id))
  return http.post<{
    rounds: Array<{
      round: number
      actions: any[]
      score_after: number
      score_before: number
      issues_before: number
      issues_after: number
    }>
    model_name: string | null
    target_issue_count: number
    target_reached: boolean
    final_score: number
    final_issue_count: number
    needs_human_count: number
    needs_human_sample: any[]
  }>(`/courses/${params.course_id}/graph/auto-repair?${q.toString()}`, null, {
    timeout: 300000,
  })
}

export function listRelations(
  courseId: number,
  params: { version_id?: number | null; status?: string } = {},
) {
  return http.get<RelationOut[]>(`/courses/${courseId}/relations`, { params })
}

export function createRelation(courseId: number, payload: RelationCreate) {
  return http.post<RelationOut>(`/courses/${courseId}/relations`, payload)
}

export function getRelation(relationId: number) {
  return http.get<RelationOut>(`/relations/${relationId}`)
}

export function getRelationEvidence(relationId: number) {
  return http.get<EvidenceOut[]>(`/relations/${relationId}/evidence`)
}

export function updateRelation(relationId: number, payload: RelationUpdate) {
  return http.put<RelationOut>(`/relations/${relationId}`, payload)
}

export function deleteRelation(relationId: number) {
  return http.delete<{ message: string }>(`/relations/${relationId}`)
}

export function approveRelation(relationId: number) {
  return http.post<RelationOut>(`/relations/${relationId}/approve`)
}

export function rejectRelation(relationId: number) {
  return http.post<RelationOut>(`/relations/${relationId}/reject`)
}

export function reverseRelation(relationId: number) {
  return http.post<RelationOut>(`/relations/${relationId}/reverse`)
}

export function getGraph(courseId: number, versionId?: number | null) {
  return http.get<GraphOut>(`/courses/${courseId}/graph`, {
    params: versionId ? { version_id: versionId } : {},
  })
}

export function qualityReport(courseId: number, versionId?: number | null) {
  return http.get<{ report: QualityReportOut; issues: QualityReportOut['issues'] }>(
    `/courses/${courseId}/graph/quality-report`,
    { params: versionId ? { version_id: versionId } : {} },
  )
}

export function publishGraph(courseId: number, versionId: number) {
  return http.post<GraphVersionOut>(`/courses/${courseId}/graph/publish`, null, {
    params: { version_id: versionId },
  })
}

export function approveGraphVersion(courseId: number, versionId: number) {
  return http.post<{
    version_id: number
    status: string
    approved: {
      chapters: number
      knowledge_points: number
      relations: number
    }
    approved_total: number
  }>(`/courses/${courseId}/graph/versions/${versionId}/approve`)
}

export function listVersions(courseId: number) {
  return http.get<GraphVersionOut[]>(`/courses/${courseId}/graph/versions`)
}

export function activateVersion(courseId: number, versionId: number) {
  return http.post<GraphVersionOut>(`/courses/${courseId}/graph/versions/${versionId}/activate`)
}

export function compareVersions(courseId: number, baseVersionId: number, targetVersionId: number) {
  return http.get<{
    base_version_id: number
    target_version_id: number
    added_knowledge_points: string[]
    removed_knowledge_points: string[]
    added_relations: string[]
    removed_relations: string[]
  }>(`/courses/${courseId}/graph/versions/compare`, {
    params: { base_version_id: baseVersionId, target_version_id: targetVersionId },
  })
}
