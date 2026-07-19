from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import ExportJob, User
from app.db.session import get_db
from app.schemas.export import ExportJobOut, ExportRequest
from app.services.export_service import create_export


router = APIRouter()


@router.post("/courses/{course_id}/exports", response_model=ExportJobOut)
def export_graph(course_id: int, payload: ExportRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return create_export(db, current_user, course, payload)


@router.get("/courses/{course_id}/exports", response_model=list[ExportJobOut])
def list_exports(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    return db.execute(select(ExportJob).where(ExportJob.course_id == course_id).order_by(ExportJob.created_at.desc())).scalars().all()


@router.get("/exports/{export_id}/download")
def download_export(export_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    job = db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=404, detail="EXPORT_NOT_FOUND")
    require_course_access(job.course_id, db, current_user)
    return FileResponse(job.file_path, filename=job.file_path.rsplit("/", 1)[-1])
