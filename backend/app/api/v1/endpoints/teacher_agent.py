from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import GraphVersion, User
from app.db.session import get_db
from app.services.teacher_agent_service import run_adjust_agent


router = APIRouter()


class AgentChatMessage(BaseModel):
    role: str = Field(..., description="user 或 assistant")
    content: str = Field(...)


class AgentChatRequest(BaseModel):
    course_id: int
    version_id: Optional[int] = None
    message: str
    history: List[AgentChatMessage] = Field(default_factory=list)
    model_config_id: Optional[int] = None


class AgentChatResponse(BaseModel):
    reply: str
    tool_log: List[Dict[str, Any]] = Field(default_factory=list)
    iterations: int = 0


@router.post("/adjust", response_model=AgentChatResponse)
async def adjust(
    payload: AgentChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """教师用自然语言调整图谱：agent 自动调用工具搜索/修改。"""
    version_id = payload.version_id
    if version_id is None:
        # 自动选当前 draft 或 waiting_review 的最新版本
        v = db.query(GraphVersion).filter(
            GraphVersion.course_id == payload.course_id,
            GraphVersion.status.in_(["draft", "waiting_review"]),
        ).order_by(GraphVersion.id.desc()).first()
        if not v:
            raise HTTPException(status_code=404, detail="未找到可调整的图谱版本")
        version_id = v.id
    history = [{"role": h.role, "content": h.content} for h in payload.history]
    result = await run_adjust_agent(
        db,
        course_id=payload.course_id,
        version_id=version_id,
        user_message=payload.message,
        model_config_id=payload.model_config_id,
        requested_by=current_user.id,
        history=history,
    )
    return AgentChatResponse(**result)