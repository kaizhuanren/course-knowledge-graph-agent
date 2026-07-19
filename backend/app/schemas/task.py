from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class KGBuildRequest(BaseModel):
    course_id: int
    document_ids: List[int] = Field(default_factory=list)
    model_config_id: Optional[int] = None
    embedding_config_id: Optional[int] = None
    agent_config_id: Optional[int] = None
    schema_mode: str = "strict"
    build_options: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("schema_mode")
    @classmethod
    def validate_schema_mode(cls, value: str) -> str:
        if value not in {"strict", "hybrid", "loose"}:
            raise ValueError("schema_mode must be strict, hybrid, or loose")
        return value


class BuildTaskOut(ORMModel):
    id: int
    task_code: str
    course_id: int
    version_id: Optional[int]
    requested_by: int
    document_ids_json: str
    model_config_id: Optional[int]
    embedding_config_id: Optional[int]
    agent_config_id: Optional[int]
    schema_mode: str
    build_options_json: str
    status: str
    current_stage: Optional[str]
    progress: float
    failed_stage: Optional[str]
    error_message: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class TaskEventOut(ORMModel):
    id: int
    task_id: int
    event_type: str
    stage: Optional[str]
    message: str
    payload_json: str
    created_at: datetime
