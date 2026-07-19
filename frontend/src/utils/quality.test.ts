import { describe, expect, it } from 'vitest'
import { qualityIssueRoute } from './quality'

describe('quality issue routing', () => {
  it('uses backend issue names', () => {
    expect(qualityIssueRoute(7, 'duplicate_knowledge_point')).toBe('/courses/7/knowledge-points?duplicates=1')
    expect(qualityIssueRoute(7, 'prerequisite_cycle')).toBe('/courses/7/graph')
    expect(qualityIssueRoute(7, 'no_evidence_relation')).toBe('/courses/7/relations')
  })
})
