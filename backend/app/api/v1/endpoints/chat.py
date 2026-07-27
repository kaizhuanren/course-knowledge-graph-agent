import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.integrations.llm.client import OpenAICompatibleClient, resolve_config
from app.integrations.rag.chroma import RetrievedSource, retrieve_chunks
from app.schemas.chat import ChatRequest
from app.services import agent_config_service


router = APIRouter()


def _sse(event: str, data) -> str:
    return "event: {}\ndata: {}\n\n".format(event, json.dumps(data, ensure_ascii=False))


def _question(messages: list[dict[str, str]]) -> str:
    for message in reversed(messages):
        if message["role"] == "user":
            return message["content"]
    return messages[-1]["content"]


def _source_payload(source: RetrievedSource) -> dict:
    return {
        "chunk_id": source.chunk_id,
        "document_id": source.document_id,
        "page_number": source.page_number,
        "slide_number": source.slide_number,
        "chapter_title": source.chapter_title,
        "quote": source.quote,
        "score": source.score,
    }


@router.post("/stream")
async def stream_chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.course_id is not None:
        require_course_access(payload.course_id, db, current_user)
    messages = [message.model_dump() for message in payload.messages]
    agent_config = agent_config_service.resolve_config(db, agent_type="chat")
    sources: list[RetrievedSource] = []
    if payload.use_rag and payload.course_id is not None:
        try:
            sources = await retrieve_chunks(
                db,
                payload.course_id,
                _question(messages),
                payload.top_k,
                payload.embedding_config_id,
                current_user.id,
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="RAG_NOT_READY") from exc
    context = "\n\n".join(source.quote for source in sources)
    prompt = (
        agent_config.prompt_template
        .replace("{{course}}", str(payload.course_id or "通用课程"))
        .replace("{{question}}", _question(messages))
        .replace("{{context}}", context or "当前未提供检索资料")
    )
    messages.insert(
        0,
        {
            "role": "system",
            "content": "{}\n\n{}".format(agent_config.system_prompt, prompt),
        },
    )
    agent_config.usage_count += 1
    db.commit()

    config = resolve_config(db, "chat", payload.model_config_id)

    async def generator() -> AsyncGenerator[str, None]:
        local_db = SessionLocal()
        try:
            if sources:
                yield _sse("sources", [_source_payload(source) for source in sources])
            client = OpenAICompatibleClient(config)
            async for content in client.stream(
                messages,
                local_db,
                current_user.id,
                payload.course_id,
                module_name="rag_chat" if sources else "chat_stream",
            ):
                yield _sse("token", {"content": content})
            yield _sse("done", {"sources": len(sources)})
        except Exception:
            yield _sse("error", {"message": "模型调用失败"})
        finally:
            local_db.close()

    return StreamingResponse(generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
