"""Configuration loader and validator for SLG Autonomous AI Trading Network."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Dict, List, Optional
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: Optional[str], default: int) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


class Settings(BaseModel):
    """Typed application settings loaded strictly from environment variables."""

    # Application
    APP_NAME: str = Field(default_factory=lambda: os.getenv("APP_NAME", "SLG_AUTONOMOUS_AI_TRADING_NETWORK"))
    APP_ENV: str = Field(default_factory=lambda: os.getenv("APP_ENV", "production"))
    APP_HOST: str = Field(default_factory=lambda: os.getenv("APP_HOST", "0.0.0.0"))
    APP_PORT: int = Field(default_factory=lambda: _parse_int(os.getenv("APP_PORT"), 8000))
    APP_TIMEZONE: str = Field(default_factory=lambda: os.getenv("APP_TIMEZONE", "Asia/Dhaka"))
    LOG_LEVEL: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    # AI Providers
    OPENAI_API_KEY: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    OPENAI_MODEL: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o"))
    ANTHROPIC_API_KEY: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    ANTHROPIC_MODEL: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"))
    GEMINI_API_KEY: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    GEMINI_MODEL: str = Field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.0-flash"))
    GROQ_API_KEY: str = Field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    GROQ_MODEL: str = Field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    DEEPSEEK_API_KEY: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""))
    DEEPSEEK_MODEL: str = Field(default_factory=lambda: os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))

    # Binance
    BINANCE_API_KEY: str = Field(default_factory=lambda: os.getenv("BINANCE_API_KEY", ""))
    BINANCE_API_SECRET: str = Field(default_factory=lambda: os.getenv("BINANCE_API_SECRET", ""))
    BINANCE_BASE_URL: str = Field(default_factory=lambda: os.getenv("BINANCE_BASE_URL", ""))
    BINANCE_ENVIRONMENT: str = Field(default_factory=lambda: os.getenv("BINANCE_ENVIRONMENT", "testnet").lower())

    # cTrader
    CTRADER_CLIENT_ID: str = Field(default_factory=lambda: os.getenv("CTRADER_CLIENT_ID", ""))
    CTRADER_CLIENT_SECRET: str = Field(default_factory=lambda: os.getenv("CTRADER_CLIENT_SECRET", ""))
    CTRADER_ACCESS_TOKEN: str = Field(default_factory=lambda: os.getenv("CTRADER_ACCESS_TOKEN", ""))
    CTRADER_REFRESH_TOKEN: str = Field(default_factory=lambda: os.getenv("CTRADER_REFRESH_TOKEN", ""))
    CTRADER_ACCOUNT_ID: str = Field(default_factory=lambda: os.getenv("CTRADER_ACCOUNT_ID", ""))
    CTRADER_ENVIRONMENT: str = Field(default_factory=lambda: os.getenv("CTRADER_ENVIRONMENT", "demo").lower())
    CTRADER_REDIRECT_URI: str = Field(default_factory=lambda: os.getenv("CTRADER_REDIRECT_URI", ""))

    # NewsAPI
    NEWSAPI_API_KEY: str = Field(default_factory=lambda: os.getenv("NEWSAPI_API_KEY", ""))
    NEWSAPI_BASE_URL: str = Field(default_factory=lambda: os.getenv("NEWSAPI_BASE_URL", "https://newsapi.org/v2"))

    # Telegram
    TELEGRAM_BOT_TOKEN: str = Field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    TELEGRAM_CHAT_ID: str = Field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", ""))
    TELEGRAM_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("TELEGRAM_ENABLED"), True))

    # Database & Cache
    DATABASE_URL: str = Field(default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./slg_local_state.db"))
    REDIS_URL: str = Field(default_factory=lambda: os.getenv("REDIS_URL", ""))

    # Trading Control
    TRADING_MODE: str = Field(default_factory=lambda: os.getenv("TRADING_MODE", "demo").lower())
    AUTO_TRADING_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("AUTO_TRADING_ENABLED"), False))
    REQUIRE_TRADE_APPROVAL: bool = Field(default_factory=lambda: _parse_bool(os.getenv("REQUIRE_TRADE_APPROVAL"), True))
    LIVE_TRADING_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("LIVE_TRADING_ENABLED"), False))
    ENABLE_BREAK_EVEN: bool = Field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_BREAK_EVEN"), True))
    ENABLE_TRAILING_STOP: bool = Field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_TRAILING_STOP"), True))
    ENABLE_PARTIAL_CLOSE: bool = Field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_PARTIAL_CLOSE"), True))

    # Video Automation
    LIVE_VIDEO_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("LIVE_VIDEO_ENABLED"), True))
    LIVE_VIDEO_SOURCE_URL: str = Field(default_factory=lambda: os.getenv("LIVE_VIDEO_SOURCE_URL", ""))
    LIVE_VIDEO_SOURCE_TYPE: str = Field(default_factory=lambda: os.getenv("LIVE_VIDEO_SOURCE_TYPE", "hls").lower())
    LIVE_VIDEO_TITLE: str = Field(default_factory=lambda: os.getenv("LIVE_VIDEO_TITLE", "SLG LIVE MARKET FEED"))
    LIVE_VIDEO_AUTO_RECONNECT: bool = Field(default_factory=lambda: _parse_bool(os.getenv("LIVE_VIDEO_AUTO_RECONNECT"), True))
    LIVE_VIDEO_AI_ANALYSIS_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("LIVE_VIDEO_AI_ANALYSIS_ENABLED"), True))
    LIVE_VIDEO_FRAME_INTERVAL_SECONDS: int = Field(default_factory=lambda: max(1, _parse_int(os.getenv("LIVE_VIDEO_FRAME_INTERVAL_SECONDS"), 5)))
    LIVE_VIDEO_MAX_PROCESSING_FPS: int = Field(default_factory=lambda: max(1, _parse_int(os.getenv("LIVE_VIDEO_MAX_PROCESSING_FPS"), 1)))
    VIDEO_STORAGE_PATH: str = Field(default_factory=lambda: os.getenv("VIDEO_STORAGE_PATH", "/tmp/slg-video"))
    VIDEO_RECORDING_ENABLED: bool = Field(default_factory=lambda: _parse_bool(os.getenv("VIDEO_RECORDING_ENABLED"), False))
    VIDEO_RECORDING_RETENTION_HOURS: int = Field(default_factory=lambda: max(1, _parse_int(os.getenv("VIDEO_RECORDING_RETENTION_HOURS"), 24)))

    # Dashboard & CORS
    DASHBOARD_URL: str = Field(default_factory=lambda: os.getenv("DASHBOARD_URL", "http://localhost:3000"))
    BACKEND_PUBLIC_URL: str = Field(default_factory=lambda: os.getenv("BACKEND_PUBLIC_URL", "http://localhost:8000"))
    CORS_ALLOWED_ORIGINS: str = Field(default_factory=lambda: os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"))

    # Security
    SECRET_KEY: str = Field(default_factory=lambda: os.getenv("SECRET_KEY", ""))
    JWT_SECRET_KEY: str = Field(default_factory=lambda: os.getenv("JWT_SECRET_KEY", ""))
    ADMIN_USERNAME: str = Field(default_factory=lambda: os.getenv("ADMIN_USERNAME", "admin"))
    ADMIN_PASSWORD_HASH: str = Field(default_factory=lambda: os.getenv("ADMIN_PASSWORD_HASH", ""))

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def effective_binance_base_url(self) -> str:
        if self.BINANCE_BASE_URL:
            return self.BINANCE_BASE_URL.rstrip("/")
        if self.BINANCE_ENVIRONMENT == "production":
            return "https://api.binance.com"
        return "https://testnet.binance.vision"

    def is_live_mode(self) -> bool:
        return self.TRADING_MODE == "live" and self.LIVE_TRADING_ENABLED

    def is_demo_mode(self) -> bool:
        return self.TRADING_MODE == "demo" and not self.LIVE_TRADING_ENABLED

    def validate_mode_consistency(self) -> List[str]:
        """Ensure Demo and Real configurations are never silently mixed."""
        errors: List[str] = []
        if self.TRADING_MODE not in {"demo", "live"}:
            errors.append(f"Invalid TRADING_MODE '{self.TRADING_MODE}'. Must be 'demo' or 'live'.")
            return errors

        if self.TRADING_MODE == "demo":
            if self.LIVE_TRADING_ENABLED:
                errors.append("Unsafe mix: TRADING_MODE=demo cannot have LIVE_TRADING_ENABLED=true.")
            if self.CTRADER_ENVIRONMENT != "demo":
                errors.append("Unsafe mix: TRADING_MODE=demo requires CTRADER_ENVIRONMENT=demo.")
            if self.BINANCE_ENVIRONMENT != "testnet":
                errors.append("Unsafe mix: TRADING_MODE=demo requires BINANCE_ENVIRONMENT=testnet.")

        if self.TRADING_MODE == "live":
            if not self.LIVE_TRADING_ENABLED:
                errors.append("Incomplete live config: TRADING_MODE=live requires LIVE_TRADING_ENABLED=true.")
            if self.CTRADER_ENVIRONMENT != "live":
                errors.append("Unsafe mix: TRADING_MODE=live requires CTRADER_ENVIRONMENT=live.")
            if self.BINANCE_ENVIRONMENT != "production":
                errors.append("Unsafe mix: TRADING_MODE=live requires BINANCE_ENVIRONMENT=production.")
        return errors

    def validate_startup(self) -> Dict[str, object]:
        """Validate startup configuration and report non-fatal warnings vs fatal errors."""
        warnings: List[str] = []
        errors: List[str] = self.validate_mode_consistency()

        if not self.SECRET_KEY or not self.JWT_SECRET_KEY:
            warnings.append("SECRET_KEY or JWT_SECRET_KEY is empty; ephemeral runtime keys will be used for this session.")
        if not self.ADMIN_PASSWORD_HASH:
            warnings.append("ADMIN_PASSWORD_HASH is not configured; admin login will be locked until configured.")

        ai_configured = any([
            self.OPENAI_API_KEY,
            self.ANTHROPIC_API_KEY,
            self.GEMINI_API_KEY,
            self.GROQ_API_KEY,
            self.DEEPSEEK_API_KEY,
        ])
        if not ai_configured:
            warnings.append("No AI provider API keys configured; AI agents will report unavailable.")

        if self.TELEGRAM_ENABLED and (not self.TELEGRAM_BOT_TOKEN or not self.TELEGRAM_CHAT_ID):
            warnings.append("TELEGRAM_ENABLED=true but bot token or chat ID is missing; Telegram alerts disabled.")

        if self.LIVE_VIDEO_ENABLED and not self.LIVE_VIDEO_SOURCE_URL:
            warnings.append("LIVE_VIDEO_ENABLED=true but LIVE_VIDEO_SOURCE_URL is empty; video stream idle.")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "mode": self.TRADING_MODE,
        }

    def secret_values(self) -> List[str]:
        candidates = [
            self.OPENAI_API_KEY,
            self.ANTHROPIC_API_KEY,
            self.GEMINI_API_KEY,
            self.GROQ_API_KEY,
            self.DEEPSEEK_API_KEY,
            self.BINANCE_API_KEY,
            self.BINANCE_API_SECRET,
            self.CTRADER_CLIENT_SECRET,
            self.CTRADER_ACCESS_TOKEN,
            self.CTRADER_REFRESH_TOKEN,
            self.NEWSAPI_API_KEY,
            self.TELEGRAM_BOT_TOKEN,
            self.SECRET_KEY,
            self.JWT_SECRET_KEY,
            self.ADMIN_PASSWORD_HASH,
        ]
        return [s for s in candidates if s and len(s) >= 6]

    def masked_summary(self) -> Dict[str, object]:
        return {
            "app_name": self.APP_NAME,
            "app_env": self.APP_ENV,
            "timezone": self.APP_TIMEZONE,
            "trading_mode": self.TRADING_MODE,
            "ctrader_environment": self.CTRADER_ENVIRONMENT,
            "binance_environment": self.BINANCE_ENVIRONMENT,
            "auto_trading_enabled": self.AUTO_TRADING_ENABLED,
            "require_trade_approval": self.REQUIRE_TRADE_APPROVAL,
            "live_trading_enabled": self.LIVE_TRADING_ENABLED,
            "providers": {
                "openai": bool(self.OPENAI_API_KEY),
                "anthropic": bool(self.ANTHROPIC_API_KEY),
                "gemini": bool(self.GEMINI_API_KEY),
                "groq": bool(self.GROQ_API_KEY),
                "deepseek": bool(self.DEEPSEEK_API_KEY),
                "binance": bool(self.BINANCE_API_KEY and self.BINANCE_API_SECRET),
                "ctrader": bool(self.CTRADER_CLIENT_ID and self.CTRADER_ACCESS_TOKEN),
                "newsapi": bool(self.NEWSAPI_API_KEY),
                "telegram": bool(self.TELEGRAM_ENABLED and self.TELEGRAM_BOT_TOKEN and self.TELEGRAM_CHAT_ID),
            },
            "video": {
                "enabled": self.LIVE_VIDEO_ENABLED,
                "source_type": self.LIVE_VIDEO_SOURCE_TYPE,
                "source_configured": bool(self.LIVE_VIDEO_SOURCE_URL),
                "title": self.LIVE_VIDEO_TITLE,
            },
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    load_dotenv(override=(os.getenv('APP_ENV') != 'test'))
    get_settings.cache_clear()
    return get_settings()
