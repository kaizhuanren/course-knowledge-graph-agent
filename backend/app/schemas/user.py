from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(default=None, max_length=128)
    role: Literal["admin", "teacher", "student"] = "teacher"
    is_active: bool = True


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(default=None, max_length=128)
    role: Optional[Literal["admin", "teacher", "student"]] = None
    is_active: Optional[bool] = None


class ResetPasswordPayload(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class AdminUserOut(BaseModel):
    id: int
    username: str
    email: Optional[str]
    role: str
    full_name: Optional[str]
    is_active: bool
    course_count: int = 0
    last_active: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
