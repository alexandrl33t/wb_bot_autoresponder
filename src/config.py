from pydantic import Field, validator
from pydantic_settings import BaseSettings
from typing import Optional
import logging
import sys
from pathlib import Path


class Settings(BaseSettings):
    """Application settings with validation"""

    base_dir: str = str(Path(__file__).parent.parent.absolute())
    # Telegram Bot Configuration
    telegram_bot_token: str = Field(..., description="Telegram bot token")
    telegram_provider_token: str = Field(
        ..., description="Telegram payment provider token"
    )

    # Database Configuration
    database_url: str = Field(
        default="postgresql://postgres:123@localhost:5432/wb_bot",
        description="Database connection URL",
    )
    fernet_key: str = Field(..., description="Fernet encryption key (32 bytes base64)")

    # Google Sheets Configuration
    google_service_account_json: str = Field(
        default="credentials.json", description="Path to Google service account JSON"
    )

    # YooKassa Configuration (Optional)
    yookassa_shop_id: Optional[str] = Field(
        default=None, description="YooKassa shop ID"
    )
    yookassa_secret_key: Optional[str] = Field(
        default=None, description="YooKassa secret key"
    )

    free_responses_limit: int = Field(
        default=500, ge=1, le=10000, description="Free responses limit"
    )

    # Logging Configuration
    log_level: str = Field(default="INFO", description="Logging level")
    log_format: str = Field(
        default="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
        description="Log format",
    )
    log_file: Optional[str] = Field(default=None, description="Log file path")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @validator("fernet_key")
    def validate_fernet_key(cls, v):
        """Validate Fernet key format"""
        if len(v) != 44:  # Base64 encoded 32 bytes
            raise ValueError(
                "Fernet key must be 44 characters long (base64 encoded 32 bytes)"
            )
        return v

    @validator("telegram_bot_token")
    def validate_bot_token(cls, v):
        """Validate Telegram bot token format"""
        if not v or ":" not in v:
            raise ValueError("Invalid Telegram bot token format")
        return v

    @validator("database_url")
    def validate_database_url(cls, v):
        """Validate database URL format"""
        if not v.startswith(("postgresql://", "sqlite:///")):
            raise ValueError("Database URL must start with postgresql:// or sqlite:///")
        return v

    @validator("log_level")
    def validate_log_level(cls, v):
        """Validate log level"""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"Log level must be one of: {valid_levels}")
        return v.upper()


def setup_logging(settings: Settings) -> None:
    """Setup logging configuration"""
    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, settings.log_level),
        format=settings.log_format,
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    # Add file handler if specified
    if settings.log_file:
        file_handler = logging.FileHandler(settings.log_file)
        file_handler.setLevel(getattr(logging, settings.log_level))
        file_handler.setFormatter(logging.Formatter(settings.log_format))
        logging.getLogger().addHandler(file_handler)

    # Configure specific loggers
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


# Global settings instance
settings = Settings()
