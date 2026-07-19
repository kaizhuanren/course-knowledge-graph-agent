from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class DocumentOut(ORMModel):
    id: int
    course_id: int
    file_name: str
    file_type: str
    mime_type: Optional[str]
    file_sha256: str
    file_size: int
    parse_status: str
    chunk_count: int
    error_message: Optional[str]
    uploaded_by: int
    created_at: datetime
    updated_at: datetime


class ChunkOut(ORMModel):
    id: int
    chunk_code: str
    document_id: int
    course_id: int
    chapter_title: Optional[str]
    page_number: Optional[int]
    slide_number: Optional[int]
    paragraph_index: Optional[int]
    element_id: Optional[int]
    text: str
    metadata_json: str
    embedding_id: Optional[str]
    embedding_status: str
    created_at: datetime


class ParseResult(BaseModel):
    document: DocumentOut
    chunk_count: int


class DocumentElementOut(ORMModel):
    id: int
    document_id: int
    course_id: int
    asset_id: Optional[int]
    element_type: str
    page_number: Optional[int]
    slide_number: Optional[int]
    order_index: int
    bbox_json: str
    chapter_title: Optional[str]
    text: str
    ocr_text: Optional[str]
    description: Optional[str]
    metadata_json: str
    parser_name: str
    status: str
    created_at: datetime


class DocumentAssetOut(ORMModel):
    id: int
    document_id: int
    course_id: int
    asset_type: str
    mime_type: Optional[str]
    file_sha256: str
    page_number: Optional[int]
    slide_number: Optional[int]
    bbox_json: str
    ocr_text: Optional[str]
    description: Optional[str]
    parser_name: str
    model_name: Optional[str]
    status: str
    created_at: datetime
