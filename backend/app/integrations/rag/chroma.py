import asyncio
import hashlib
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import DocumentChunk
from app.integrations.llm.client import ResolvedLLMConfig, _record_call, resolve_config


@dataclass(frozen=True)
class RetrievedSource:
    chunk_id: int
    document_id: int
    page_number: Optional[int]
    slide_number: Optional[int]
    chapter_title: Optional[str]
    quote: str
    score: Optional[float]


def _collection_name(course_id: int, config: ResolvedLLMConfig) -> str:
    suffix = hashlib.sha1(config.model_name.encode("utf-8")).hexdigest()[:10]
    return "course_{}_{}".format(course_id, suffix)


def _embeddings(config: ResolvedLLMConfig) -> Any:
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=config.model_name,
        api_key=config.api_key,
        base_url=config.base_url,
        chunk_size=32,
    )


def _store(course_id: int, config: ResolvedLLMConfig) -> Any:
    from chromadb.config import Settings as ChromaSettings
    from langchain_chroma import Chroma

    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=_collection_name(course_id, config),
        embedding_function=_embeddings(config),
        persist_directory=str(settings.chroma_dir),
        client_settings=ChromaSettings(anonymized_telemetry=False),
    )


async def index_chunks(
    db: Session,
    chunks: list[DocumentChunk],
    embedding_config_id: Optional[int] = None,
    user_id: Optional[int] = None,
    course_id: Optional[int] = None,
    task_id: Optional[int] = None,
) -> int:
    if not chunks:
        return 0
    config = resolve_config(db, "embedding", embedding_config_id)
    store = _store(chunks[0].course_id, config)
    documents = []
    ids = []
    for chunk in chunks:
        documents.append(
            {
                "page_content": chunk.text,
                "metadata": {
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "course_id": chunk.course_id,
                    "page_number": chunk.page_number or 0,
                    "slide_number": chunk.slide_number or 0,
                    "chapter_title": chunk.chapter_title or "",
                },
            }
        )
        ids.append(chunk.embedding_id or "chunk:{}".format(chunk.id))
    started_at = perf_counter()
    try:
        from langchain_core.documents import Document

        await asyncio.to_thread(
            store.add_documents,
            [Document(page_content=item["page_content"], metadata=item["metadata"]) for item in documents],
            ids=ids,
        )
        _record_call(
            db,
            user_id,
            course_id or chunks[0].course_id,
            task_id,
            "embedding_index",
            config.model_name,
            "success",
            started_at,
        )
        return len(chunks)
    except Exception as exc:
        _record_call(
            db,
            user_id,
            course_id or chunks[0].course_id,
            task_id,
            "embedding_index",
            config.model_name,
            "failed",
            started_at,
            error_message=str(exc),
        )
        raise


async def retrieve_chunks(
    db: Session,
    course_id: int,
    query: str,
    top_k: int = 5,
    embedding_config_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> list[RetrievedSource]:
    config = resolve_config(db, "embedding", embedding_config_id)
    store = _store(course_id, config)
    started_at = perf_counter()
    try:
        matches = await asyncio.to_thread(store.similarity_search_with_score, query, top_k)
        sources = []
        for document, score in matches:
            metadata = document.metadata
            sources.append(
                RetrievedSource(
                    chunk_id=int(metadata.get("chunk_id", 0)),
                    document_id=int(metadata.get("document_id", 0)),
                    page_number=int(metadata.get("page_number", 0)) or None,
                    slide_number=int(metadata.get("slide_number", 0)) or None,
                    chapter_title=metadata.get("chapter_title") or None,
                    quote=document.page_content,
                    score=float(score) if score is not None else None,
                )
            )
        _record_call(db, user_id, course_id, None, "rag_retrieval", config.model_name, "success", started_at)
        return sources
    except Exception as exc:
        _record_call(db, user_id, course_id, None, "rag_retrieval", config.model_name, "failed", started_at, error_message=str(exc))
        raise
