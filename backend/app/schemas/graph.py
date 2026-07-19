from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class EvidenceOut(ORMModel):
    id: int
    course_id: int
    version_id: int
    entity_type: str
    entity_id: int
    document_id: int
    chunk_id: int
    element_id: Optional[int] = None
    asset_id: Optional[int] = None
    quote: str
    confidence: float
    chunk_code: Optional[str] = None
    page_number: Optional[int] = None
    slide_number: Optional[int] = None
    bbox_json: Optional[str] = None
    asset_url: Optional[str] = None


class ChapterCreate(BaseModel):
    version_id: int
    title: str
    level: int = 1
    parent_id: Optional[int] = None
    order_index: int = 0


class ChapterUpdate(BaseModel):
    title: Optional[str] = None
    level: Optional[int] = None
    parent_id: Optional[int] = None
    order_index: Optional[int] = None
    status: Optional[str] = None


class ChapterOut(ORMModel):
    id: int
    chapter_code: str
    course_id: int
    version_id: int
    title: str
    level: int
    parent_id: Optional[int]
    order_index: int
    status: str
    confidence: float
    created_at: datetime
    updated_at: datetime


class KnowledgePointCreate(BaseModel):
    version_id: int
    chapter_id: Optional[int] = None
    name: str
    normalized_name: Optional[str] = None
    aliases: List[str] = []
    definition: Optional[str] = None
    difficulty: int = Field(default=3, ge=1, le=5)
    importance: str = "medium"
    confidence: float = Field(default=0.8, ge=0, le=1)


class KnowledgePointUpdate(BaseModel):
    chapter_id: Optional[int] = None
    name: Optional[str] = None
    normalized_name: Optional[str] = None
    aliases: Optional[List[str]] = None
    definition: Optional[str] = None
    difficulty: Optional[int] = Field(default=None, ge=1, le=5)
    importance: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    status: Optional[str] = None


class KnowledgePointMerge(BaseModel):
    master_id: int
    duplicate_ids: List[int] = Field(min_length=1)


class KnowledgePointOut(ORMModel):
    id: int
    kp_code: str
    course_id: int
    version_id: int
    chapter_id: Optional[int]
    name: str
    normalized_name: str
    aliases_json: str
    definition: Optional[str]
    difficulty: int
    importance: str
    confidence: float
    status: str
    is_deleted: bool
    created_by_agent: Optional[str]
    created_at: datetime
    updated_at: datetime


class RelationCreate(BaseModel):
    version_id: int
    source_type: str
    source_id: int
    target_type: str
    target_id: int
    relation_type: str
    description: Optional[str] = None
    confidence: float = Field(default=0.8, ge=0, le=1)

    @field_validator("relation_type")
    @classmethod
    def validate_relation_type(cls, value: str) -> str:
        allowed = {
            "CONTAINS", "SUB_CONCEPT_OF", "PREREQUISITE_OF", "RELATED_TO",
            "PART_OF", "EXAMPLE_OF", "APPLIED_IN", "DERIVED_FROM",
        }
        if value not in allowed:
            raise ValueError("unsupported relation type")
        return value


class RelationUpdate(BaseModel):
    source_type: Optional[str] = None
    source_id: Optional[int] = None
    target_type: Optional[str] = None
    target_id: Optional[int] = None
    relation_type: Optional[str] = None
    description: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    status: Optional[str] = None

    @field_validator("relation_type")
    @classmethod
    def validate_relation_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        return RelationCreate.validate_relation_type(value)


class RelationOut(ORMModel):
    id: int
    relation_code: str
    course_id: int
    version_id: int
    source_type: str
    source_id: int
    source_code: str
    target_type: str
    target_id: int
    target_code: str
    relation_type: str
    description: Optional[str]
    confidence: float
    status: str
    is_deleted: bool
    created_by_agent: Optional[str]
    created_at: datetime
    updated_at: datetime


class GraphVersionOut(ORMModel):
    id: int
    course_id: int
    version_code: str
    version_name: str
    status: str
    source_task_id: Optional[int]
    quality_score: float
    summary_json: str
    created_by: int
    published_by: Optional[int]
    published_at: Optional[datetime]
    created_at: datetime


class GraphNode(BaseModel):
    id: str
    db_id: int
    type: str
    label: str
    status: str
    confidence: Optional[float] = None


class GraphEdge(BaseModel):
    id: str
    db_id: int
    source: str
    target: str
    type: str
    status: str
    confidence: Optional[float] = None


class GraphOut(BaseModel):
    version: Optional[GraphVersionOut]
    nodes: List[GraphNode]
    edges: List[GraphEdge]


class QualityIssueOut(ORMModel):
    id: int
    issue_type: str
    severity: str
    message: str
    entity_type: Optional[str]
    entity_id: Optional[int]
    created_at: datetime


class QualityReportOut(ORMModel):
    id: int
    course_id: int
    version_id: int
    score: float
    summary_json: str
    created_at: datetime
    issues: List[QualityIssueOut] = Field(default_factory=list)


class QualityReportResponse(BaseModel):
    report: QualityReportOut
    issues: List[QualityIssueOut]


class VersionComparison(BaseModel):
    base_version_id: int
    target_version_id: int
    added_knowledge_points: List[str]
    removed_knowledge_points: List[str]
    added_relations: List[str]
    removed_relations: List[str]
