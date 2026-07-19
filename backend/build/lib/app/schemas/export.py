from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class ExportRequest(BaseModel):
    version_id: int
    format: str = "json"
    include_pending: bool = False
    include_evidence: bool = True


class ExportJobOut(ORMModel):
    id: int
    course_id: int
    version_id: int
    requested_by: int
    format: str
    file_path: str
    status: str
    created_at: datetime
