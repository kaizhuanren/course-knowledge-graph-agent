import os
import secrets
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
SECRET_DIR = ROOT / ".secrets"
ADMIN_PASSWORD_PATH = SECRET_DIR / "bootstrap_admin_password"


def write_env() -> None:
    if ENV_PATH.exists():
        return
    values = {
        "APP_ENV": "production",
        "DEBUG": "false",
        "DOMAIN": os.getenv("DOMAIN", "localhost"),
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "API_KEY_ENCRYPTION_KEY": secrets.token_urlsafe(48),
        "PUBLIC_REGISTRATION_ENABLED": os.getenv("PUBLIC_REGISTRATION_ENABLED", "true"),
        "CORS_ALLOWED_ORIGINS": "",
        "QWEN_API_KEY": os.getenv("QWEN_API_KEY", ""),
        "QWEN_BASE_URL": os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        "QWEN_CHAT_MODEL": os.getenv("QWEN_CHAT_MODEL", "qwen3.7-plus"),
        "QWEN_EMBEDDING_MODEL": os.getenv("QWEN_EMBEDDING_MODEL", "qwen3.7-text-embedding"),
        "OPENAI_API_KEY": os.getenv("OPENAI_API_KEY", ""),
        "OPENAI_BASE_URL": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "DEEPSEEK_API_KEY": os.getenv("DEEPSEEK_API_KEY", ""),
        "DEEPSEEK_BASE_URL": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        "DEEPSEEK_CHAT_MODEL": os.getenv("DEEPSEEK_CHAT_MODEL", "deepseek-v4-flash"),
        "LLM_EXTRACTION_CONCURRENCY": os.getenv("LLM_EXTRACTION_CONCURRENCY", "16"),
        "LLM_VERIFY_CONCURRENCY": os.getenv("LLM_VERIFY_CONCURRENCY", "20"),
        "LLM_DEDUP_CONCURRENCY": os.getenv("LLM_DEDUP_CONCURRENCY", "16"),
        "LLM_REPAIR_CONCURRENCY": os.getenv("LLM_REPAIR_CONCURRENCY", "16"),
        "BOOTSTRAP_ADMIN_USERNAME": os.getenv("BOOTSTRAP_ADMIN_USERNAME", "admin"),
        "BOOTSTRAP_ADMIN_PASSWORD_FILE": "./.secrets/bootstrap_admin_password",
    }
    ENV_PATH.write_text("\n".join("{}={}".format(key, value) for key, value in values.items()) + "\n", encoding="utf-8")
    ENV_PATH.chmod(0o600)


def write_admin_password() -> None:
    SECRET_DIR.mkdir(parents=True, exist_ok=True)
    if ADMIN_PASSWORD_PATH.exists():
        return
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "") or secrets.token_urlsafe(18)
    ADMIN_PASSWORD_PATH.write_text(password, encoding="utf-8")
    ADMIN_PASSWORD_PATH.chmod(0o600)


def main() -> None:
    write_env()
    write_admin_password()
    print("环境配置已准备：{}".format(ENV_PATH))
    print("管理员密码文件：{}".format(ADMIN_PASSWORD_PATH))


if __name__ == "__main__":
    main()
