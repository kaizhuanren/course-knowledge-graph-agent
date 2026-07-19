import asyncio
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.schemas.task import BuildTaskOut, KGBuildRequest, TaskEventOut
from app.services.task_service import create_build_task, event_bus, get_task_or_404, list_task_events, run_build_task


router = APIRouter()


@router.post("", response_model=BuildTaskOut)
async def create_task(payload: KGBuildRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(payload.course_id, db, current_user)
    task = create_build_task(db, current_user, payload)
    asyncio.create_task(run_build_task(task.id))
    return task


@router.get("/{task_id}", response_model=BuildTaskOut)
def get_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    return task


@router.get("/{task_id}/events", response_model=list[TaskEventOut])
def get_events(task_id: int, after_id: int = 0, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    return list_task_events(db, task_id, after_id)


@router.post("/{task_id}/cancel", response_model=BuildTaskOut)
def cancel_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    task.status = "cancelled"
    db.commit()
    db.refresh(task)
    return task


@router.get("/{task_id}/stream")
async def stream_events(
    task_id: int,
    last_event_id: int = Header(default=0, alias="Last-Event-ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)

    async def generator() -> AsyncGenerator[str, None]:
        local_db = SessionLocal()
        queue = event_bus.subscribe(task_id)
        last_id = int(last_event_id or 0)
        try:
            while True:
                history = list_task_events(local_db, task_id, last_id)
                for event in history:
                    last_id = event.id
                    yield "id: {}\nevent: {}\ndata: {}\n\n".format(event.id, event.event_type, event.payload_json)
                current = get_task_or_404(local_db, task_id)
                if current.status in {"waiting_review", "completed", "failed", "cancelled"} and not history:
                    break
                try:
                    await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(task_id, queue)
            local_db.close()

    return StreamingResponse(generator(), media_type="text/event-stream")
