import asyncio
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.core.config import settings
from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.schemas.task import BuildTaskOut, KGBuildRequest, TaskEventOut
from app.services.task_service import (
    create_build_task,
    event_bus,
    get_task_or_404,
    launch_build_task,
    list_task_events,
    request_task_cancellation,
)


router = APIRouter()


@router.post("", response_model=BuildTaskOut)
async def create_task(payload: KGBuildRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(payload.course_id, db, current_user)
    task = create_build_task(db, current_user, payload)
    launch_build_task(task.id)
    return task


@router.get("/{task_id}", response_model=BuildTaskOut)
def get_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    return task


@router.get("/courses/{course_id}/latest", response_model=Optional[BuildTaskOut])
def latest_task(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    from app.db.models import BuildTask
    task = db.execute(
        select(BuildTask)
        .where(BuildTask.course_id == course_id)
        .order_by(BuildTask.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    return task


@router.get("/{task_id}/events", response_model=list[TaskEventOut])
def get_events(task_id: int, after_id: int = 0, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    return list_task_events(db, task_id, after_id)


@router.post("/{task_id}/cancel", response_model=BuildTaskOut)
async def cancel_task(task_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)
    if task.status in {"waiting_review", "completed", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="TASK_ALREADY_FINISHED")
    task.status = "cancelled"
    db.commit()
    request_task_cancellation(task.id)
    db.refresh(task)
    return task


@router.get("/{task_id}/stream")
async def stream_events(
    task_id: int,
    last_event_header: int = Header(default=0, alias="Last-Event-ID"),
    last_event_id: int = Query(default=0),
    token: Optional[str] = Query(default=None, alias="token"),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="UNAUTHORIZED",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    current_user = db.get(User, int(user_id))
    if current_user is None or not current_user.is_active:
        raise credentials_exception

    task = get_task_or_404(db, task_id)
    require_course_access(task.course_id, db, current_user)

    async def generator() -> AsyncGenerator[str, None]:
        local_db = SessionLocal()
        queue = event_bus.subscribe(task_id)
        last_id = max(int(last_event_id or 0), int(last_event_header or 0))
        try:
            while True:
                history = list_task_events(local_db, task_id, last_id)
                for event in history:
                    last_id = event.id
                    yield "id: {}\nevent: message\ndata: {}\n\n".format(event.id, event.payload_json)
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
