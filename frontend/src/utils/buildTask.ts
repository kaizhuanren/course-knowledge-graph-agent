export const BUILD_OPTION_KEYS = ['chapter', 'extract', 'relation', 'dedup', 'quality'] as const

export function normalizeProgress(value: unknown): number {
  const raw = Number(value ?? 0)
  if (!Number.isFinite(raw)) return 0
  return Math.max(0, Math.min(100, Math.round(raw)))
}

export function buildOptionPayload(selectedOptions: readonly string[]): Record<string, boolean> {
  const selected = new Set(selectedOptions)
  return BUILD_OPTION_KEYS.reduce<Record<string, boolean>>((result, key) => {
    result[key] = selected.has(key)
    return result
  }, {})
}
