export function qualityIssueRoute(courseId: number, issueType: string): string {
  if (issueType === 'duplicate_knowledge_point') return `/courses/${courseId}/knowledge-points?duplicates=1`
  if (issueType === 'prerequisite_cycle' || issueType === 'isolated_knowledge_point') {
    return `/courses/${courseId}/graph`
  }
  if (issueType === 'no_evidence_relation') return `/courses/${courseId}/relations`
  return `/courses/${courseId}/knowledge-points`
}
