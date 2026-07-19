from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import DocumentAsset, User
from app.db.session import get_db
from app.schemas.document import ChunkOut, DocumentAssetOut, DocumentElementOut, DocumentOut, ParseResult
from app.services import document_service


router = APIRouter()


@router.post("/courses/{course_id}/documents/upload", response_model=DocumentOut)
def upload_document(course_id: int, file: UploadFile, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return document_service.upload_document(db, current_user, course, file)


@router.get("/courses/{course_id}/documents", response_model=list[DocumentOut])
def list_documents(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    return document_service.list_documents(db, course_id)


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    return document


@router.delete("/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    document_service.delete_document(db, current_user, document)
    return {"message": "ok"}


@router.post("/documents/{document_id}/parse", response_model=ParseResult)
async def parse_document(
    document_id: int,
    enable_vision: bool = False,
    vision_config_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    parsed = document_service.parse_document(db, current_user, document)
    if enable_vision:
        await document_service.describe_document_assets(db, parsed, current_user.id, vision_config_id)
    await document_service.index_document_chunks(db, parsed, user_id=current_user.id)
    db.refresh(parsed)
    return {"document": parsed, "chunk_count": parsed.chunk_count}


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut])
def get_document_chunks(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    return document_service.get_chunks(db, document_id)


@router.get("/document-chunks/{chunk_id}", response_model=ChunkOut)
def get_chunk(chunk_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    chunk = db.get(document_service.DocumentChunk, chunk_id)
    if chunk is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="CHUNK_NOT_FOUND")
    require_course_access(chunk.course_id, db, current_user)
    return chunk


@router.get("/documents/{document_id}/elements", response_model=list[DocumentElementOut])
def get_document_elements(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    return document_service.get_elements(db, document_id)


@router.get("/documents/{document_id}/assets", response_model=list[DocumentAssetOut])
def get_document_assets(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    return document_service.get_assets(db, document_id)


@router.get("/document-assets/{asset_id}/content")
def get_document_asset_content(asset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    asset = db.get(DocumentAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="DOCUMENT_ASSET_NOT_FOUND")
    require_course_access(asset.course_id, db, current_user)
    return FileResponse(asset.file_path, media_type=asset.mime_type, filename=asset.file_path.rsplit("/", 1)[-1])
