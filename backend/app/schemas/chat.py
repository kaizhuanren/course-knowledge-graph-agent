from typing import Literal, Optional

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=32000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=50)
    model_config_id: Optional[int] = None
    course_id: Optional[int] = None
    embedding_config_id: Optional[int] = None
    use_rag: bool = True
    top_k: int = Field(default=5, ge=1, le=10)
