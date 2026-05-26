from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    SECRET_KEY: str = "dev-secret-change-in-production"
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: List[str] = ["*"]

    ASTERISK_HOST: str = "asterisk"
    ASTERISK_RTP_START: int = 10000

    # Groq (LLM + Whisper)
    GROQ_API_KEY: str = ""
    LLM_PROVIDER: str = "groq"
    LLM_MODEL: str = "llama-3.3-70b-versatile"
    WHISPER_PROVIDER: str = "groq"
    WHISPER_MODEL: str = "whisper-large-v3"

    # TTS
    TTS_PROVIDER: str = "edge"
    EDGE_TTS_VOICE: str = "en-US-AriaNeural"

    REDIS_URL: str = "redis://redis:6379/0"
    SESSION_TTL_SECONDS: int = 3600

    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@postgres:5432/voice_agent"
    )


settings = Settings()
