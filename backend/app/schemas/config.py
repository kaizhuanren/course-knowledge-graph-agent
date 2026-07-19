from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class LLMConfigCreate(BaseModel):
    provider: str
    capability: str = "chat"
    model_name: str
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=4096, ge=1)
    is_default: bool = False
    is_active: bool = True


class LLMConfigUpdate(BaseModel):
    provider: Optional[str] = None
    capability: Optional[str] = None
    model_name: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    max_tokens: Optional[int] = Field(default=None, ge=1)
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class LLMConfigOut(ORMModel):
    id: int
    provider: str
    capability: str
    model_name: str
    base_url: Optional[str]
    api_key_masked: str = ""
    temperature: float
    max_tokens: int
    is_default: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
