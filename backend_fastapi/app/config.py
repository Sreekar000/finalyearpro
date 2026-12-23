from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_TITLE: str = "AI/ML-Based Stock Market Decision-Support and Strategy Analysis System"
    APP_SUBTITLE: str = "AI-Powered Stock Discovery, Rule-Based Strategy Evaluation, Signal Generation and Investment Decision-Support Platform"
    APP_VERSION: str = "1.0.0"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'vtp_dss.db').as_posix()}"

    JWT_SECRET: str = "vtp-dss-dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7

    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    MARKET_DATA_PRIMARY: str = "yfinance"
    TWELVE_DATA_API_KEY: str = ""
    ALPHA_VANTAGE_API_KEY: str = ""
    FINNHUB_API_KEY: str = ""
    MARKET_DATA_CACHE_TTL_SECONDS: int = 300
    NSE_UNIVERSE_SYNC_LIMIT: int = 0

    LLM_PROVIDER: str = "none"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-haiku-latest"

    SCHEDULER_ENABLED: bool = True
    SCAN_INTERVAL_MINUTES: int = 30
    PRICE_REFRESH_MINUTES: int = 15
    MARKET_TIMEZONE: str = "Asia/Kolkata"
    RESPECT_MARKET_HOURS: bool = True

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_ENABLED: bool = False

    ML_MODELS_DIR: str = str(BASE_DIR / "artifacts" / "models")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
