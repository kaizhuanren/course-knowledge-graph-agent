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
        # 百炼 Embedding API 单次最多 20 条（qwen3.7-text-embedding 等），超过会返回 400
        chunk_size=20,
        # 关掉 langchain 默认的 token 预分词，否则它会把 token id 数组发给百炼，
        # 百炼返回 400 "input.contents is neither str nor list of str"
        check_embedding_ctx_length=False,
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
    # 先把所有 chunk 准备好（page_content + metadata + id）
    documents = []
    ids = []
    chunk_index_by_id = {}
    for chunk in chunks:
        documents.append({
            "page_content": chunk.text,
            "metadata": {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "course_id": chunk.course_id,
                "page_number": chunk.page_number or 0,
                "slide_number": chunk.slide_number or 0,
                "chapter_title": chunk.chapter_title or "",
            },
        })
        eid = chunk.embedding_id or "chunk:{}".format(chunk.id)
        ids.append(eid)
        chunk_index_by_id[eid] = chunk
    started_at = perf_counter()
    try:
        from langchain_core.documents import Document
        from openai import AsyncOpenAI

        # 用 async client + 手动 batch + 进度事件 + 重试
        client = AsyncOpenAI(api_key=config.api_key, base_url=config.base_url)
        batch_size = 20
        total = len(documents)
        last_emit_at = 0.0
        loop = asyncio.get_event_loop()
        for batch_idx in range(0, total, batch_size):
            end = min(batch_idx + batch_size, total)
            batch_docs = documents[batch_idx:end]
            batch_ids = ids[batch_idx:end]
            batch_texts = [d["page_content"] for d in batch_docs]
            batch_num = batch_idx // batch_size + 1
            total_batches = (total + batch_size - 1) // batch_size
            # 失败的 batch 重试 3 次（百炼偶发 5000203 Embedding_pipeline_Error）
            last_err = None
            for attempt in range(3):
                try:
                    resp = await client.embeddings.create(
                        model=config.model_name, input=batch_texts
                    )
                    embeddings = [item.embedding for item in resp.data]
                    # 用 sync to_thread 写回 chroma（保持原来 add_documents 行为）
                    await asyncio.to_thread(
                        store._collection.upsert,
                        metadatas=[d["metadata"] for d in batch_docs],
                        embeddings=embeddings,
                        documents=[d["page_content"] for d in batch_docs],
                        ids=batch_ids,
                    )
                    last_err = None
                    break
                except Exception as exc:
                    last_err = exc
                    if attempt < 2:
                        await asyncio.sleep(2 ** attempt)
            if last_err is not None:
                raise last_err

            # 发送进度事件（throttle 到 2 秒一次，或最后一批必发）
            now = loop.time()
            if task_id is not None and (now - last_emit_at >= 2.0 or end >= total):
                # 进度从 22 增长到 24（参考 task_service.py 的进度区间）
                pct = 22 + round((end / total) * 2)
                from app.services.task_service import emit_event
                from app.db.models import BuildTask
                task = db.get(BuildTask, task_id) if task_id else None
                if task is not None:
                    await emit_event(
                        db, task, "embedding_batch_done", "embedding",
                        f"向量索引已写入 {end}/{total} 个 chunk（第 {batch_num}/{total_batches} 批）",
                        pct,
                        {"indexed": end, "total": total, "batch": batch_num, "total_batches": total_batches},
                    )
                last_emit_at = now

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
        return total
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
