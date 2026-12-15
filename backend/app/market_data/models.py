"""Market data domain models with explicit data quality and freshness metadata."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DataStatus = Literal["live", "delayed", "unavailable"]


class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


class TickerSnapshot(BaseModel):
    symbol: str
    asset_class: Literal["forex", "gold", "oil", "crypto"]
    source: str
    bid: Optional[float] = None
    ask: Optional[float] = None
    last: Optional[float] = None
    spread: Optional[float] = None
    spread_bps: Optional[float] = None
    volume_24h: Optional[float] = None
    data_status: DataStatus = "unavailable"
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error: Optional[str] = None


class NewsItem(BaseModel):
    title: str
    source: str
    url: str
    published_at: str
    summary: str = ""
    sentiment_hint: str = "neutral"


class MarketCondition(BaseModel):
    symbol: str
    timeframe: str
    regime: str  # trending_up, trending_down, ranging, high_volatility, illiquid, unknown
    atr: Optional[float] = None
    rsi: Optional[float] = None
    ema_fast: Optional[float] = None
    ema_slow: Optional[float] = None
    volatility_pct: Optional[float] = None
    spread_bps: Optional[float] = None
    quality_ok: bool = False
    quality_notes: List[str] = Field(default_factory=list)
    data_status: DataStatus = "unavailable"


class MarketBundle(BaseModel):
    symbol: str
    asset_class: str
    ticker: TickerSnapshot
    candles_by_tf: Dict[str, List[Candle]] = Field(default_factory=dict)
    condition: MarketCondition
    news: List[NewsItem] = Field(default_factory=list)
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
