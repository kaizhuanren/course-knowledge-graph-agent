import os
from pathlib import Path


class Settings:
    app_name = os.getenv("APP_NAME", "course-kg-agent")
    app_env = os.getenv("APP_ENV", "development")
    debug = os.getenv("DEBUG", "true").lower() == "true"
    database_url = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    jwt_secret_key = os.getenv("JWT_SECRET_KEY", "change-me")
    jwt_algorithm = "HS256"
    jwt_access_token_expire_minutes = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    api_key_encryption_key = os.getenv("API_KEY_ENCRYPTION_KEY", "change-me")
    upload_dir = Path(os.getenv("UPLOAD_DIR", "./storage/uploads"))
    export_dir = Path(os.getenv("EXPORT_DIR", "./storage/exports"))
    max_upload_size_mb = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
    allowed_file_types = {"pdf", "pptx", "docx", "txt", "md"}


settings = Settings()
