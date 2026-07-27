import os
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


class Settings:
    app_name = os.getenv("APP_NAME", "course-kg-agent")
    app_env = os.getenv("APP_ENV", "development")
    debug = _env_bool("DEBUG", True)
    database_url = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    jwt_secret_key = os.getenv("JWT_SECRET_KEY", "change-me")
    jwt_algorithm = "HS256"
    jwt_access_token_expire_minutes = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    api_key_encryption_key = os.getenv("API_KEY_ENCRYPTION_KEY", "change-me")
    upload_dir = Path(os.getenv("UPLOAD_DIR", "./storage/uploads"))
    export_dir = Path(os.getenv("EXPORT_DIR", "./storage/exports"))
    chroma_dir = Path(os.getenv("CHROMA_DIR", "./storage/chroma"))
    max_upload_size_mb = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
    allowed_file_types = {"pdf", "pptx", "docx", "txt", "md", "png", "jpg", "jpeg", "webp"}
    document_parser_backend = os.getenv("DOCUMENT_PARSER_BACKEND", "native").lower()
    document_parser_url = os.getenv("DOCUMENT_PARSER_URL", "")
    scanned_page_text_threshold = int(os.getenv("SCANNED_PAGE_TEXT_THRESHOLD", "40"))
    vision_description_enabled = _env_bool("VISION_DESCRIPTION_ENABLED", False)
    qwen_vision_model = os.getenv("QWEN_VISION_MODEL", "qwen3-vl-flash")
    qwen_api_key = os.getenv("QWEN_API_KEY", os.getenv("BAILIAN_API_KEY", os.getenv("DASHSCOPE_API_KEY", "")))
    # 百炼（阿里云大模型服务平台，原 DashScope / 灵积）的 OpenAI 兼容模式端点
    # 控制台已迁至 https://bailian.console.aliyun.com/，但 API 域名保持不变
    # 国际版（新加坡）请改为 https://dashscope-intl.aliyuncs.com/compatible-mode/v1
    qwen_base_url = os.getenv("QWEN_BASE_URL", os.getenv("BAILIAN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"))
    openai_api_key = os.getenv("OPENAI_API_KEY", "")
    openai_base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
    deepseek_base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    deepseek_chat_model = os.getenv("DEEPSEEK_CHAT_MODEL", "deepseek-v4-flash")
    qwen_chat_model = os.getenv("QWEN_CHAT_MODEL", "qwen3.7-plus")
    qwen_embedding_model = os.getenv("QWEN_EMBEDDING_MODEL", "qwen3.7-text-embedding")
    llm_extraction_concurrency = max(1, min(64, int(os.getenv("LLM_EXTRACTION_CONCURRENCY", "16"))))
    llm_verify_concurrency = max(1, min(64, int(os.getenv("LLM_VERIFY_CONCURRENCY", "20"))))
    llm_dedup_concurrency = max(1, min(64, int(os.getenv("LLM_DEDUP_CONCURRENCY", "16"))))
    llm_repair_concurrency = max(1, min(64, int(os.getenv("LLM_REPAIR_CONCURRENCY", "16"))))
    public_registration_enabled = _env_bool("PUBLIC_REGISTRATION_ENABLED", True)
    cors_allowed_origins = [item.strip() for item in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if item.strip()]


settings = Settings()
