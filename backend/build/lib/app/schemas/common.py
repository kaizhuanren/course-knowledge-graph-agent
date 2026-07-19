from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message: str = "ok"


class Page(BaseModel):
    data: List[Any]
    pagination: Dict[str, int]
    message: str = "ok"


class AuditLogOut(ORMModel):
    id: int
    user_id: Optional[int]
    course_id: Optional[int]
    entity_type: Optional[str]
    entity_id: Optional[int]
    action: str
    created_at: datetime


class CallLogOut(ORMModel):
    id: int
    user_id: Optional[int]
    course_id: Optional[int]
    task_id: Optional[int]
    module_name: Optional[str]
    model_name: Optional[str]
    status: str
    latency_ms: Optional[int]
    error_message: Optional[str]
    created_at: datetime
