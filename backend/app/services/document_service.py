import base64
import hashlib
import shutil
from pathlib import Path
from typing import List, Optional

from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Course, Document, DocumentAsset, DocumentChunk, DocumentElement, User
from app.integrations.llm.client import OpenAICompatibleClient, resolve_config
from app.integrations.parsers.document_parser import DocumentParser
from app.integrations.parsers.base import split_text
from app.schemas.document import DocumentOut
from app.services.audit_service import audit
from app.utils.codes import next_code
from app.utils.files import safe_extension, sha256_file, sha256_text
from app.utils.json import dumps, loads


def list_documents(db: Session, course_id: int) -> List[Document]:
    return db.execute(select(Document).where(Document.course_id == course_id).order_by(Document.created_at.desc())).scalars().all()


def get_document_or_404(db: Session, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="DOCUMENT_NOT_FOUND")
    return document


def get_chunks(db: Session, document_id: int) -> List[DocumentChunk]:
    return db.execute(select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.id)).scalars().all()


def get_elements(db: Session, document_id: int) -> List[DocumentElement]:
    return db.execute(
        select(DocumentElement).where(DocumentElement.document_id == document_id).order_by(DocumentElement.order_index, DocumentElement.id)
    ).scalars().all()


def get_assets(db: Session, document_id: int) -> List[DocumentAsset]:
    return db.execute(
        select(DocumentAsset).where(DocumentAsset.document_id == document_id).order_by(DocumentAsset.id)
    ).scalars().all()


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
        db.execute(delete(DocumentElement).where(DocumentElement.document_id == document.id))
        old_assets = get_assets(db, document.id)
        for asset in old_assets:
            Path(asset.file_path).unlink(missing_ok=True)
        db.execute(delete(DocumentAsset).where(DocumentAsset.document_id == document.id))
        course = db.get(Course, document.course_id)
        count = 0
        asset_dir = Path(document.file_path).parent / "assets"
        asset_dir.mkdir(parents=True, exist_ok=True)
        for order_index, block in enumerate(blocks, start=1):
            asset = None
            bbox_json = dumps(list(block.bbox)) if block.bbox else "null"
            if block.asset_bytes:
                extension = (block.asset_extension or "png").lower().lstrip(".")
                asset_path = asset_dir / "asset_{:04d}.{}".format(order_index, extension)
                asset_path.write_bytes(block.asset_bytes)
                asset = DocumentAsset(
                    document_id=document.id,
                    course_id=document.course_id,
                    asset_type=block.element_type,
                    file_path=str(asset_path),
                    mime_type=block.mime_type,
                    file_sha256=hashlib.sha256(block.asset_bytes).hexdigest(),
                    page_number=block.page_number,
                    slide_number=block.slide_number,
                    bbox_json=bbox_json,
                    ocr_text=block.ocr_text,
                    description=block.description,
                    parser_name=block.parser_name,
                    status="described" if block.description else "extracted",
                )
                db.add(asset)
                db.flush()
            element = DocumentElement(
                document_id=document.id,
                course_id=document.course_id,
                asset_id=asset.id if asset else None,
                element_type=block.element_type,
                page_number=block.page_number,
                slide_number=block.slide_number,
                order_index=order_index,
                bbox_json=bbox_json,
                chapter_title=block.chapter_title,
                text=block.text or "",
                ocr_text=block.ocr_text,
                description=block.description,
                metadata_json=dumps(block.metadata or {}),
                parser_name=block.parser_name,
                status="parsed",
            )
            db.add(element)
            db.flush()
            searchable_text = (block.text or block.ocr_text or block.description or "").strip()
            for text_part in split_text(searchable_text):
                metadata = {
                    "file_name": document.file_name,
                    "file_type": document.file_type,
                    "page_number": block.page_number,
                    "slide_number": block.slide_number,
                    "paragraph_index": block.paragraph_index,
                    "chapter_title": block.chapter_title,
                    "element_id": element.id,
                    "element_type": block.element_type,
                    "asset_id": asset.id if asset else None,
                    "bbox": list(block.bbox) if block.bbox else None,
                    **(block.metadata or {}),
                }
                chunk = DocumentChunk(
                    chunk_code=next_code(db, course, "CHUNK"),
                    document_id=document.id,
                    course_id=document.course_id,
                    chapter_title=block.chapter_title,
                    page_number=block.page_number,
                    slide_number=block.slide_number,
                    paragraph_index=block.paragraph_index,
                    element_id=element.id,
                    text=text_part,
                    text_hash=sha256_text(text_part),
                    metadata_json=dumps(metadata),
                    embedding_status="pending",
                )
                db.add(chunk)
                db.flush()
                chunk.embedding_id = "chunk:{}:{}:{}".format(document.course_id, document.id, chunk.id)
                count += 1
        document.chunk_count = count
        document.parse_status = "parsed" if blocks else "failed"
        if not blocks:
            document.error_message = "文档未解析出有效元素"
        audit(db, user.id, "parse_document", document.course_id, "document", document.id, after={"chunk_count": count})
        db.commit()
    except Exception as exc:
        document.parse_status = "failed"
        document.error_message = str(exc)[:1000]
        db.commit()
    db.refresh(document)
    return document


async def describe_document_assets(
    db: Session,
    document: Document,
    user_id: int,
    vision_config_id: Optional[int] = None,
) -> int:
    assets = [asset for asset in get_assets(db, document.id) if asset.status == "extracted"]
    if not assets:
        return 0
    try:
        resolved = resolve_config(db, "vision", vision_config_id)
    except HTTPException:
        return 0
    client = OpenAICompatibleClient(resolved)
    course = db.get(Course, document.course_id)
    described = 0
    for asset in assets:
        image_bytes = Path(asset.file_path).read_bytes()
        encoded = base64.b64encode(image_bytes).decode("ascii")
        mime_type = asset.mime_type or "image/png"
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "请分析这张课程资料图片。只返回 JSON："
                            '{"description":"客观、可检索的图片内容描述",'
                            '"ocr_text":"图片中可确认的文字",'
                            '"element_type":"figure|chart|diagram|table|formula|screenshot"}。'
                            "不要推测图片中不存在的知识。"
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": "data:{};base64,{}".format(mime_type, encoded)}},
                ],
            }
        ]
        try:
            response = await client.complete(
                messages,
                db,
                user_id=user_id,
                course_id=document.course_id,
                module_name="document_image_description",
            )
            content = response.content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = loads(content, {})
            if not isinstance(data, dict):
                data = {"description": response.content.strip()}
            asset.description = str(data.get("description") or "").strip() or None
            asset.ocr_text = str(data.get("ocr_text") or asset.ocr_text or "").strip() or None
            asset.asset_type = str(data.get("element_type") or asset.asset_type)
            asset.model_name = resolved.model_name
            asset.status = "described"
            element = db.execute(select(DocumentElement).where(DocumentElement.asset_id == asset.id)).scalars().first()
            if element:
                element.description = asset.description
                element.ocr_text = asset.ocr_text
                element.element_type = asset.asset_type
                searchable = "\n".join(item for item in [asset.description, asset.ocr_text] if item)
                if searchable and not db.execute(
                    select(DocumentChunk).where(DocumentChunk.element_id == element.id)
                ).scalars().first():
                    chunk = DocumentChunk(
                        chunk_code=next_code(db, course, "CHUNK"),
                        document_id=document.id,
                        course_id=document.course_id,
                        chapter_title=element.chapter_title,
                        page_number=element.page_number,
                        slide_number=element.slide_number,
                        paragraph_index=element.order_index,
                        element_id=element.id,
                        text=searchable,
                        text_hash=sha256_text(searchable),
                        metadata_json=dumps(
                            {
                                "file_name": document.file_name,
                                "element_id": element.id,
                                "asset_id": asset.id,
                                "element_type": asset.asset_type,
                                "bbox": loads(element.bbox_json, None),
                            }
                        ),
                        embedding_status="pending",
                    )
                    db.add(chunk)
                    db.flush()
                    chunk.embedding_id = "chunk:{}:{}:{}".format(document.course_id, document.id, chunk.id)
                    document.chunk_count += 1
            described += 1
            db.commit()
        except Exception as exc:
            asset.status = "failed"
            asset.description = "视觉解析失败：{}".format(str(exc)[:300])
            db.commit()
    return described


async def index_document_chunks(
    db: Session,
    document: Document,
    embedding_config_id: Optional[int] = None,
    user_id: Optional[int] = None,
    task_id: Optional[int] = None,
    strict: bool = False,
) -> int:
    from app.integrations.rag.chroma import index_chunks

    chunks = get_chunks(db, document.id)
    if not chunks:
        return 0
    try:
        count = await index_chunks(
            db,
            chunks,
            embedding_config_id=embedding_config_id,
            user_id=user_id,
            course_id=document.course_id,
            task_id=task_id,
        )
        for chunk in chunks:
            chunk.embedding_status = "indexed"
        document.parse_status = "indexed"
        document.error_message = None
        db.commit()
        return count
    except Exception as exc:
        for chunk in chunks:
            chunk.embedding_status = "failed"
        if document.parse_status != "failed":
            document.parse_status = "parsed"
        document.error_message = "向量索引失败：{}".format(str(exc)[:500])
        db.commit()
        if strict:
            raise
        return 0


def delete_document(db: Session, user: User, document: Document) -> None:
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.execute(delete(DocumentElement).where(DocumentElement.document_id == document.id))
    for asset in get_assets(db, document.id):
        Path(asset.file_path).unlink(missing_ok=True)
    db.execute(delete(DocumentAsset).where(DocumentAsset.document_id == document.id))
    audit(db, user.id, "delete_document", document.course_id, "document", document.id)
    db.delete(document)
    db.commit()
