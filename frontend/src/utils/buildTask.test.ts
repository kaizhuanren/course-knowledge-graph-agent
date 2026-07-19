import { describe, expect, it } from 'vitest'
import { buildOptionPayload, normalizeProgress } from './buildTask'

describe('build task utilities', () => {
  it('uses backend 0-100 progress without multiplying it again', () => {
    expect(normalizeProgress(2)).toBe(2)
    expect(normalizeProgress(45.6)).toBe(46)
    expect(normalizeProgress(120)).toBe(100)
    expect(normalizeProgress('bad')).toBe(0)
  })

  it('sends explicit false values for unchecked stages', () => {
    expect(buildOptionPayload(['chapter', 'quality'])).toEqual({
      chapter: true,
      extract: false,
      relation: false,
      dedup: false,
      quality: true,
    })
  })
})
