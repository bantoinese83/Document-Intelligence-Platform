"""Application configuration management.

This module handles all application settings using Pydantic Settings,
which automatically loads values from environment variables and .env files.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All settings can be overridden via environment variables or a .env file.
    Settings are validated using Pydantic's type system.

    Attributes:
        PROJECT_NAME: Name of the application.
        API_V1_PREFIX: URL prefix for API v1 endpoints.
        DATABASE_URL: PostgreSQL connection string with pgvector support.
        STORAGE_PATH: Local filesystem path for storing uploaded files.
        EMBEDDING_MODEL_NAME: HuggingFace model name for text embeddings.
        TESSERACT_CMD: Optional path to Tesseract executable (if not in PATH).
        LOG_LEVEL: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        LOG_FILE: Optional path to log file (enables file logging if set).
        LOG_ROTATION: Log file rotation size (e.g., "10 MB").
        LOG_RETENTION: Log file retention period (e.g., "7 days").

    Example:
        ```python
        settings = get_settings()
        print(settings.PROJECT_NAME)  # "Document Intelligence Platform"
        ```
    """
    # Core API
    PROJECT_NAME: str = "Document Intelligence Platform"
    API_V1_PREFIX: str = "/api/v1"

    # Storage / DB
    DATABASE_URL: str = Field(
        default="postgresql+psycopg2://user:password@localhost:5432/docdb"
    )

    # File storage (simple local path example; replace with S3, etc. in prod)
    STORAGE_PATH: str = "./data/storage"

    # Embeddings
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"

    # OCR
    TESSERACT_CMD: str | None = (
        None  # e.g. "C:/Program Files/Tesseract-OCR/tesseract.exe"
    )

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str | None = (
        None  # Set to path like "./logs/app.log" to enable file logging
    )
    LOG_ROTATION: str = "10 MB"  # Rotate log files when they reach this size
    LOG_RETENTION: str = "7 days"  # Keep logs for this duration

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache
def get_settings() -> Settings:
    """Get application settings (cached).

    Returns:
        Settings: Application configuration object.

    Note:
        Settings are cached after first load for performance.
        To reload settings, restart the application or clear the cache.
    """
    return Settings()
