import shutil
from pathlib import Path
from typing import List

from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Course, Document, DocumentChunk, User
from app.integrations.parsers.document_parser import DocumentParser
from app.schemas.document import DocumentOut
from app.services.audit_service import audit
from app.utils.codes import next_code
from app.utils.files import safe_extension, sha256_file, sha256_text
from app.utils.json import dumps


def list_documents(db: Session, course_id: int) -> List[Document]:
    return db.execute(select(Document).where(Document.course_id == course_id).order_by(Document.created_at.desc())).scalars().all()


def get_document_or_404(db: Session, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="DOCUMENT_NOT_FOUND")
    return document


def get_chunks(db: Session, document_id: int) -> List[DocumentChunk]:
    return db.execute(select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.id)).scalars().all()


def upload_document(db: Session, user: User, course: Course, upload: UploadFile) -> Document:
    ext = safe_extension(upload.filename or "")
    if ext not in settings.allowed_file_types:
        raise HTTPException(status_code=400, detail="UNSUPPORTED_FILE_TYPE")

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = settings.upload_dir / "course_{}".format(course.id) / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / "upload.{}".format(ext)

    size = 0
    with tmp_path.open("wb") as fh:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > settings.max_upload_size_mb * 1024 * 1024:
                tmp_path.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail="FILE_TOO_LARGE")
            fh.write(chunk)

    digest = sha256_file(tmp_path)
    document = Document(
        course_id=course.id,
        file_name=upload.filename or "original.{}".format(ext),
        file_type=ext,
        mime_type=upload.content_type,
        file_path="",
        file_sha256=digest,
        file_size=size,
        uploaded_by=user.id,
    )
    db.add(document)
    db.flush()

    doc_dir = settings.upload_dir / "course_{}".format(course.id) / "document_{}".format(document.id)
    doc_dir.mkdir(parents=True, exist_ok=True)
    final_path = doc_dir / "original.{}".format(ext)
    shutil.move(str(tmp_path), str(final_path))
    document.file_path = str(final_path)
    audit(db, user.id, "upload_document", course.id, "document", document.id)
    db.commit()
    db.refresh(document)
    return document


def parse_document(db: Session, user: User, document: Document) -> Document:
    parser = DocumentParser()
    document.parse_status = "parsing"
    document.error_message = None
    db.commit()
    try:
        blocks = parser.parse(Path(document.file_path), document.file_type)
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        course = db.get(Course, document.course_id)
        count = 0
        for block in blocks:
            if not block.text.strip():
                continue
            chunk = DocumentChunk(
                chunk_code=next_code(db, course, "CHUNK"),
                document_id=document.id,
                course_id=document.course_id,
                chapter_title=block.chapter_title,
                page_number=block.page_number,
                slide_number=block.slide_number,
                paragraph_index=block.paragraph_index,
                text=block.text,
                text_hash=sha256_text(block.text),
                metadata_json=dumps(
                    {
                        "file_name": document.file_name,
                        "file_type": document.file_type,
                        "page_number": block.page_number,
                        "slide_number": block.slide_number,
                        "paragraph_index": block.paragraph_index,
                        "chapter_title": block.chapter_title,
                    }
                ),
                embedding_status="pending",
            )
            db.add(chunk)
            db.flush()
            chunk.embedding_id = "chunk:{}:{}:{}".format(document.course_id, document.id, chunk.id)
            chunk.embedding_status = "indexed"
            count += 1
        document.chunk_count = count
        document.parse_status = "indexed" if count else "failed"
        if count == 0:
            document.error_message = "文档未解析出有效文本"
        audit(db, user.id, "parse_document", document.course_id, "document", document.id, after={"chunk_count": count})
        db.commit()
    except Exception as exc:
        document.parse_status = "failed"
        document.error_message = str(exc)[:1000]
        db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, user: User, document: Document) -> None:
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    audit(db, user.id, "delete_document", document.course_id, "document", document.id)
    db.delete(document)
    db.commit()
