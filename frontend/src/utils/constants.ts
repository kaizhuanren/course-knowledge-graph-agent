export const STATUS_TAG_TYPE: Record<string, 'success' | 'warning' | 'info' | 'danger' | 'primary'> = {
  approved: 'success',
  published: 'success',
  indexed: 'success',
  completed: 'success',
  pending: 'warning',
  running: 'primary',
  parsing: 'primary',
  parsed: 'primary',
  waiting_review: 'warning',
  draft: 'info',
  archived: 'info',
  superseded: 'info',
  modified: 'primary',
  rejected: 'info',
  cancelled: 'info',
  failed: 'danger',
}

export const STATUS_LABEL: Record<string, string> = {
  approved: '已通过',
  published: '已发布',
  indexed: '已索引',
  completed: '已完成',
  pending: '待审核',
  running: '运行中',
  parsing: '解析中',
  parsed: '已解析',
  waiting_review: '等待审核',
  draft: '草稿',
  archived: '已归档',
  superseded: '已替代',
  modified: '已修改',
  rejected: '已驳回',
  cancelled: '已取消',
  failed: '失败',
}

export const RELATION_LABEL: Record<string, string> = {
  CONTAINS: '包含',
  SUB_CONCEPT_OF: '子概念',
  PREREQUISITE_OF: '前置',
  RELATED_TO: '相关',
  PART_OF: '从属',
  EXAMPLE_OF: '示例',
  APPLIED_IN: '应用于',
  DERIVED_FROM: '派生',
}

export const IMPORTANCE_LABEL: Record<string, string> = {
  low: '低',
  medium: '中',
  high: '高',
}

export const SEVERITY_TAG_TYPE: Record<string, 'success' | 'warning' | 'info' | 'danger'> = {
  low: 'info',
  medium: 'warning',
  high: 'danger',
}

export const SEVERITY_LABEL: Record<string, string> = {
  low: '轻微',
  medium: '中等',
  high: '严重',
}

export const ISSUE_LABEL: Record<string, string> = {
  duplicate_knowledge_point: '疑似重复',
  isolated_knowledge_point: '孤立节点',
  prerequisite_cycle: '前驱环路',
  no_evidence_kp: '知识点无证据',
  no_evidence_relation: '关系无证据',
  low_confidence_kp: '低置信度知识点',
}

export const CAPABILITY_LABEL: Record<string, string> = {
  chat: '对话',
  embedding: '嵌入',
  vision: '视觉',
}

export const SCHEMA_MODE_LABEL: Record<string, string> = {
  strict: '严格',
  loose: '宽松',
  hybrid: '混合',
}
