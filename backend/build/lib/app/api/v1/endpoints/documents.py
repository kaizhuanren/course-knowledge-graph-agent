from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import User
from app.db.session import get_db
from app.schemas.document import ChunkOut, DocumentOut, ParseResult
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
def parse_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = document_service.get_document_or_404(db, document_id)
    require_course_access(document.course_id, db, current_user)
    parsed = document_service.parse_document(db, current_user, document)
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
