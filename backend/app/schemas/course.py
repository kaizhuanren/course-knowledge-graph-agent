from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CourseCreate(BaseModel):
    course_code: str = Field(min_length=1, max_length=32)
    course_name: str = Field(min_length=1, max_length=255)
    subject: Optional[str] = None
    description: Optional[str] = None
    visibility: str = "private"


class CourseUpdate(BaseModel):
    course_code: Optional[str] = None
    course_name: Optional[str] = None
    subject: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[str] = None


class CourseOut(ORMModel):
    id: int
    course_code: str
    course_name: str
    subject: Optional[str]
    description: Optional[str]
    owner_user_id: int
    visibility: str
    active_version_id: Optional[int]
    workflow_status: Optional[str] = None
    review_version_id: Optional[int] = None
    review_version_code: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CourseSummary(BaseModel):
    course: CourseOut
    document_count: int
    chunk_count: int
    knowledge_point_count: int
    relation_count: int
    pending_review_count: int
    current_version_id: Optional[int] = None
