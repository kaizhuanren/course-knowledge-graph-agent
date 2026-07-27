export type Role = 'admin' | 'teacher' | 'student'

export interface UserOut {
  id: number
  username: string
  email?: string | null
  role: Role
  full_name?: string | null
  is_active: boolean
  course_count?: number
  last_active?: string | null
  created_at: string
  updated_at?: string
}

export interface AdminUserCreate {
  username: string
  password: string
  email?: string | null
  full_name?: string | null
  role: Role
  is_active: boolean
}

export interface AdminUserUpdate {
  email?: string | null
  full_name?: string | null
  role?: Role
  is_active?: boolean
}

export interface TokenOut {
  access_token: string
  token_type: string
  user: UserOut
}

export interface CourseOut {
  id: number
  course_code: string
  course_name: string
  subject?: string | null
  description?: string | null
  owner_user_id: number
  visibility: string
  active_version_id?: number | null
  workflow_status?: string | null
  review_version_id?: number | null
  review_version_code?: string | null
  created_at: string
  updated_at: string
}

export interface CourseCreate {
  course_code: string
  course_name: string
  subject?: string | null
  description?: string | null
  visibility?: string
}

export interface CourseUpdate {
  course_code?: string
  course_name?: string
  subject?: string | null
  description?: string | null
  visibility?: string
}

export interface CourseSummary {
  course: CourseOut
  document_count: number
  chunk_count: number
  knowledge_point_count: number
  relation_count: number
  pending_review_count: number
  current_version_id?: number | null
}

export type ParseStatus =
  | 'pending'
  | 'parsing'
  | 'parsed'
  | 'indexed'
  | 'failed'

export interface DocumentOut {
  id: number
  course_id: number
  file_name: string
  file_type: string
  mime_type?: string | null
  file_sha256: string
  file_size: number
  parse_status: ParseStatus
  chunk_count: number
  error_message?: string | null
  uploaded_by: number
  created_at: string
  updated_at: string
}

export interface ChunkOut {
  id: number
  chunk_code: string
  document_id: number
  course_id: number
  chapter_title?: string | null
  page_number?: number | null
  slide_number?: number | null
  paragraph_index?: number | null
  element_id?: number | null
  text: string
  metadata_json: string
  embedding_id?: string | null
  embedding_status: string
  created_at: string
}

export interface ParseResult {
  document: DocumentOut
  chunk_count: number
}

export interface EvidenceOut {
  id: number
  course_id: number
  version_id: number
  entity_type: string
  entity_id: number
  document_id: number
  chunk_id: number
  element_id?: number | null
  asset_id?: number | null
  quote: string
  confidence: number
  chunk_code?: string | null
  page_number?: number | null
  slide_number?: number | null
  bbox_json?: string | null
  asset_url?: string | null
}

export interface DocumentElementOut {
  id: number
  document_id: number
  course_id: number
  asset_id?: number | null
  element_type: string
  page_number?: number | null
  slide_number?: number | null
  order_index: number
  bbox_json: string
  chapter_title?: string | null
  text: string
  ocr_text?: string | null
  description?: string | null
  metadata_json: string
  parser_name: string
  status: string
  created_at: string
}

export interface DocumentAssetOut {
  id: number
  document_id: number
  course_id: number
  asset_type: string
  mime_type?: string | null
  file_sha256: string
  page_number?: number | null
  slide_number?: number | null
  bbox_json: string
  ocr_text?: string | null
  description?: string | null
  parser_name: string
  model_name?: string | null
  status: string
  created_at: string
}

export interface ChapterCreate {
  version_id: number
  title: string
  level?: number
  parent_id?: number | null
  order_index?: number
}

export interface ChapterUpdate {
  title?: string
  level?: number
  parent_id?: number | null
  order_index?: number
  status?: string
}

export interface KnowledgePointCreate {
  version_id: number
  chapter_id?: number | null
  name: string
  normalized_name?: string | null
  aliases?: string[]
  definition?: string | null
  difficulty?: number
  importance?: string
  confidence?: number
}

export interface KnowledgePointUpdate {
  chapter_id?: number | null
  name?: string
  normalized_name?: string | null
  aliases?: string[]
  definition?: string | null
  difficulty?: number
  importance?: string
  confidence?: number
  status?: string
}

export interface RelationCreate {
  version_id: number
  source_type: string
  source_id: number
  target_type: string
  target_id: number
  relation_type: string
  description?: string | null
  confidence?: number
}

export interface RelationUpdate {
  source_type?: string
  source_id?: number
  target_type?: string
  target_id?: number
  relation_type?: string
  description?: string | null
  confidence?: number
  status?: string
}

export interface ChapterOut {
  id: number
  chapter_code: string
  course_id: number
  version_id: number
  title: string
  level: number
  parent_id?: number | null
  order_index: number
  status: string
  confidence: number
  created_at: string
  updated_at: string
}

export type KpStatus = 'pending' | 'approved' | 'rejected' | 'modified' | 'merged'
export type Importance = 'low' | 'medium' | 'high'

export interface KnowledgePointOut {
  id: number
  kp_code: string
  course_id: number
  version_id: number
  chapter_id?: number | null
  name: string
  normalized_name: string
  aliases_json: string
  definition?: string | null
  difficulty: number
  importance: Importance
  confidence: number
  status: KpStatus
  is_deleted: boolean
  created_by_agent?: string | null
  created_at: string
  updated_at: string
}

export type RelationType =
  | 'CONTAINS'
  | 'SUB_CONCEPT_OF'
  | 'PREREQUISITE_OF'
  | 'RELATED_TO'
  | 'PART_OF'
  | 'EXAMPLE_OF'
  | 'APPLIED_IN'
  | 'DERIVED_FROM'

export type RelationStatus = 'pending' | 'approved' | 'rejected' | 'modified'

export interface RelationOut {
  id: number
  relation_code: string
  course_id: number
  version_id: number
  source_type: string
  source_id: number
  source_code: string
  target_type: string
  target_id: number
  target_code: string
  relation_type: RelationType
  description?: string | null
  confidence: number
  status: RelationStatus
  is_deleted: boolean
  created_by_agent?: string | null
  created_at: string
  updated_at: string
}

export interface GraphNode {
  id: string
  db_id: number
  type: string
  label: string
  status: string
  confidence?: number | null
}

export interface GraphEdge {
  id: string
  db_id: number
  source: string
  target: string
  type: string
  status: string
  confidence?: number | null
}

export interface GraphOut {
  version?: GraphVersionOut | null
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface GraphVersionOut {
  id: number
  course_id: number
  version_code: string
  version_name: string
  status: string
  source_task_id?: number | null
  quality_score: number
  summary_json: string
  created_by: number
  published_by?: number | null
  published_at?: string | null
  created_at: string
}

export interface QualityIssueOut {
  id: number
  issue_type: string
  severity: string
  message: string
  entity_type?: string | null
  entity_id?: number | null
  created_at: string
}

export interface QualityReportOut {
  id: number
  course_id: number
  version_id: number
  score: number
  summary_json: string
  created_at: string
  issues: QualityIssueOut[]
}

export interface DuplicateCandidate {
  left: KnowledgePointOut
  right: KnowledgePointOut
  score: number
}

export interface LLMConfigOut {
  id: number
  provider: string
  capability: 'chat' | 'embedding' | 'vision'
  model_name: string
  base_url?: string | null
  api_key_masked: string
  temperature: number
  max_tokens: number
  is_default: boolean
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface AgentConfigOut {
  id: number
  code: string
  agent_type: 'build' | 'chat' | 'governance'
  name: string
  description: string
  version: string
  system_prompt: string
  prompt_template: string
  capabilities: string[]
  options: Record<string, unknown>
  is_builtin: boolean
  is_default: boolean
  is_active: boolean
  usage_count: number
  created_at: string
  updated_at: string
}

export interface AgentPromptPayload {
  system_prompt: string
  prompt_template: string
}

export interface DashboardOut {
  kpis: {
    course_count: number
    document_count: number
    knowledge_point_count: number
    pending_review_count: number
    failed_task_count: number
  }
  recent_tasks: Array<{
    id: number
    course_id: number
    course: string
    stage?: string | null
    status: string
    updated_at: string
  }>
  pending_courses: Array<{
    id: number
    name: string
    code: string
    subject?: string | null
    pending: number
    relation: number
    score: number
    status: string
  }>
  health: {
    score: number
    high_risk: number
    duplicates: number
    no_evidence: number
    low_confidence: number
  }
}

export interface KGBuildRequest {
  course_id: number
  document_ids: number[]
  model_config_id?: number | null
  embedding_config_id?: number | null
  agent_config_id?: number | null
  schema_mode: string
  build_options: Record<string, unknown>
}

export type TaskStatus =
  | 'pending'
  | 'running'
  | 'waiting_review'
  | 'completed'
  | 'failed'
  | 'cancelled'

export interface BuildTaskOut {
  id: number
  task_code: string
  course_id: number
  version_id?: number | null
  requested_by: number
  document_ids_json: string
  model_config_id?: number | null
  embedding_config_id?: number | null
  agent_config_id?: number | null
  schema_mode: string
  build_options_json: string
  status: TaskStatus
  current_stage?: string | null
  progress: number
  failed_stage?: string | null
  error_message?: string | null
  started_at?: string | null
  finished_at?: string | null
  created_at: string
  updated_at: string
}

export interface TaskEventOut {
  id: number
  task_id: number
  event_type: string
  stage?: string | null
  message: string
  payload_json: string
  created_at: string
}

export interface ExportRequest {
  version_id: number
  format: 'json' | 'csv' | 'cypher'
  include_pending: boolean
  include_evidence: boolean
}

export interface ExportJobOut {
  id: number
  course_id: number
  version_id: number
  requested_by: number
  format: string
  file_path: string
  status: string
  created_at: string
}

export interface CallLogOut {
  id: number
  user_id?: number | null
  course_id?: number | null
  task_id?: number | null
  module_name?: string | null
  model_name?: string | null
  status: string
  latency_ms?: number | null
  error_message?: string | null
  created_at: string
}

export interface AuditLogOut {
  id: number
  user_id?: number | null
  course_id?: number | null
  entity_type?: string | null
  entity_id?: number | null
  action: string
  created_at: string
}
