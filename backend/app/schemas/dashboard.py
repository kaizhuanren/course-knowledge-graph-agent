from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DashboardKpis(BaseModel):
    course_count: int
    document_count: int
    knowledge_point_count: int
    pending_review_count: int
    failed_task_count: int


class DashboardTask(BaseModel):
    id: int
    course_id: int
    course: str
    stage: Optional[str]
    status: str
    updated_at: datetime


class DashboardCourse(BaseModel):
    id: int
    name: str
    code: str
    subject: Optional[str]
    pending: int
    relation: int
    score: float
    status: str


class DashboardHealth(BaseModel):
    score: float
    high_risk: int
    duplicates: int
    no_evidence: int
    low_confidence: int


class DashboardOut(BaseModel):
    kpis: DashboardKpis
    recent_tasks: list[DashboardTask]
    pending_courses: list[DashboardCourse]
    health: DashboardHealth
