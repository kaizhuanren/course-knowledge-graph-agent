from dataclasses import dataclass
from time import perf_counter
from typing import Any, AsyncIterator, Iterable, Mapping, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_api_key
from app.db.models import CallLog, LLMConfig


@dataclass(frozen=True)
class ResolvedLLMConfig:
    provider: str
    capability: str
    model_name: str
    base_url: str
    api_key: str
    temperature: float
    max_tokens: int
    config_id: Optional[int] = None


@dataclass(frozen=True)
class ChatResult:
    content: str
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    tool_calls: Optional[list] = None


def _database_config(db: Session, capability: str, config_id: Optional[int]) -> Optional[LLMConfig]:
    if config_id is not None:
        config = db.get(LLMConfig, config_id)
        if config is None or config.capability != capability or not config.is_active:
            raise HTTPException(status_code=422, detail="INVALID_LLM_CONFIG")
        return config
    return db.execute(
        select(LLMConfig)
        .where(LLMConfig.capability == capability, LLMConfig.is_active.is_(True))
        .order_by(LLMConfig.is_default.desc(), LLMConfig.id.desc())
    ).scalars().first()


def _provider_defaults(provider: str, capability: str) -> tuple[str, str]:
    normalized = provider.lower()
    if normalized in {"openai", "gpt"}:
        return settings.openai_api_key, settings.openai_base_url
    if normalized in {"deepseek", "deep-seek"}:
        return settings.deepseek_api_key, settings.deepseek_base_url
    return settings.qwen_api_key, settings.qwen_base_url


def resolve_config(db: Session, capability: str, config_id: Optional[int] = None) -> ResolvedLLMConfig:
    config = _database_config(db, capability, config_id)
    if config is not None:
        provider_key, provider_base_url = _provider_defaults(config.provider, capability)
        api_key = decrypt_api_key(config.api_key_encrypted or "") or provider_key
        base_url = config.base_url or provider_base_url
        if not api_key:
            raise HTTPException(status_code=503, detail="LLM_API_KEY_NOT_CONFIGURED")
        return ResolvedLLMConfig(
            provider=config.provider,
            capability=config.capability,
            model_name=config.model_name,
            base_url=base_url,
            api_key=api_key,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            config_id=config.id,
        )
    if not settings.qwen_api_key:
        raise HTTPException(status_code=503, detail="LLM_CONFIG_NOT_CONFIGURED")
    if capability == "chat":
        model_name = settings.qwen_chat_model
    elif capability == "vision":
        model_name = settings.qwen_vision_model
    else:
        model_name = settings.qwen_embedding_model
    return ResolvedLLMConfig(
        provider="qwen",
        capability=capability,
        model_name=model_name,
        base_url=settings.qwen_base_url,
        api_key=settings.qwen_api_key,
        temperature=0.2,
        max_tokens=4096,
    )


def _record_call(
    db: Session,
    user_id: Optional[int],
    course_id: Optional[int],
    task_id: Optional[int],
    module_name: str,
    model_name: str,
    status: str,
    started_at: float,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    error_message: Optional[str] = None,
) -> None:
    # LLM batches run concurrently. A SQLAlchemy Session is not safe to share
    # across those coroutines, so call logging uses its own short-lived session.
    # This also keeps a logging rollback from expiring the build/repair session.
    from app.db.session import SessionLocal

    log_db = SessionLocal()
    try:
        log_db.add(
            CallLog(
                user_id=user_id,
                course_id=course_id,
                task_id=task_id,
                module_name=module_name,
                model_name=model_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                status=status,
                latency_ms=int((perf_counter() - started_at) * 1000),
                error_message=error_message[:500] if error_message else None,
            )
        )
        log_db.commit()
    except Exception:
        log_db.rollback()
    finally:
        log_db.close()


class OpenAICompatibleClient:
    def __init__(self, config: ResolvedLLMConfig):
        from openai import AsyncOpenAI

        self.config = config
        self.client = AsyncOpenAI(api_key=config.api_key, base_url=config.base_url)

    async def complete(
        self,
        messages: Iterable[Mapping[str, Any]],
        db: Session,
        user_id: Optional[int] = None,
        course_id: Optional[int] = None,
        task_id: Optional[int] = None,
        module_name: str = "chat",
        tools: Optional[list] = None,
        tool_choice: Optional[Any] = None,
    ) -> ChatResult:
        started_at = perf_counter()
        try:
            kwargs = dict(
                model=self.config.model_name,
                messages=list(messages),
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            if tools:
                kwargs["tools"] = tools
            if tool_choice is not None:
                kwargs["tool_choice"] = tool_choice
            response = await self.client.chat.completions.create(**kwargs)
            choice = response.choices[0]
            usage = response.usage
            msg = choice.message
            result = ChatResult(
                content=msg.content or "",
                prompt_tokens=getattr(usage, "prompt_tokens", None),
                completion_tokens=getattr(usage, "completion_tokens", None),
                tool_calls=getattr(msg, "tool_calls", None) or None,
            )
            _record_call(
                db,
                user_id,
                course_id,
                task_id,
                module_name,
                self.config.model_name,
                "success",
                started_at,
                result.prompt_tokens,
                result.completion_tokens,
            )
            return result
        except Exception as exc:
            _record_call(
                db,
                user_id,
                course_id,
                task_id,
                module_name,
                self.config.model_name,
                "failed",
                started_at,
                error_message=str(exc),
            )
            raise

    async def embed(
        self,
        texts: list[str],
        db: Session,
        user_id: Optional[int] = None,
        course_id: Optional[int] = None,
        task_id: Optional[int] = None,
        module_name: str = "embedding",
    ) -> list[list[float]]:
        started_at = perf_counter()
        try:
            response = await self.client.embeddings.create(model=self.config.model_name, input=texts)
            vectors = [item.embedding for item in response.data]
            _record_call(
                db,
                user_id,
                course_id,
                task_id,
                module_name,
                self.config.model_name,
                "success",
                started_at,
            )
            return vectors
        except Exception as exc:
            _record_call(
                db,
                user_id,
                course_id,
                task_id,
                module_name,
                self.config.model_name,
                "failed",
                started_at,
                error_message=str(exc),
            )
            raise

    async def stream(
        self,
        messages: Iterable[Mapping[str, str]],
        db: Session,
        user_id: Optional[int] = None,
        course_id: Optional[int] = None,
        task_id: Optional[int] = None,
        module_name: str = "chat_stream",
    ) -> AsyncIterator[str]:
        started_at = perf_counter()
        status = "success"
        error_message = None
        prompt_tokens = None
        completion_tokens = None
        try:
            response = await self.client.chat.completions.create(
                model=self.config.model_name,
                messages=list(messages),
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=True,
                stream_options={"include_usage": True},
            )
            async for chunk in response:
                usage = getattr(chunk, "usage", None)
                if usage is not None:
                    prompt_tokens = getattr(usage, "prompt_tokens", None)
                    completion_tokens = getattr(usage, "completion_tokens", None)
                if not chunk.choices:
                    continue
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as exc:
            status = "failed"
            error_message = str(exc)
            raise
        finally:
            _record_call(
                db,
                user_id,
                course_id,
                task_id,
                module_name,
                self.config.model_name,
                status,
                started_at,
                prompt_tokens,
                completion_tokens,
                error_message,
            )
