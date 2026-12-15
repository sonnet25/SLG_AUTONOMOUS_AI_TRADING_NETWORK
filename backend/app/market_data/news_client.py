"""NewsAPI client for global financial, macro, gold, oil, and crypto news."""

from __future__ import annotations

import time
from typing import List
import httpx

from app.config.settings import get_settings
from app.market_data.models import NewsItem
from app.monitoring.telemetry import telemetry_hub


class NewsAPIClient:
    """Collects financial news from NewsAPI without fabricating articles."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    async def fetch_market_news(self, query: str = "forex OR gold OR federal reserve OR oil OR bitcoin", limit: int = 10) -> List[NewsItem]:
        settings = get_settings()
        if not settings.NEWSAPI_API_KEY:
            await telemetry_hub.update_api_status("newsapi", "unconfigured", None, "NEWSAPI_API_KEY not set")
            return []

        url = f"{settings.NEWSAPI_BASE_URL.rstrip('/')}/everything"
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(
                    url,
                    params={
                        "q": query,
                        "language": "en",
                        "sortBy": "publishedAt",
                        "pageSize": limit,
                        "apiKey": settings.NEWSAPI_API_KEY,
                    },
                )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                await telemetry_hub.update_api_status("newsapi", "error", latency_ms, f"HTTP {resp.status_code}")
                return []
            articles = resp.json().get("articles", [])
            await telemetry_hub.update_api_status("newsapi", "connected", latency_ms, f"{len(articles)} articles")
            return [
                NewsItem(
                    title=a.get("title") or "",
                    source=(a.get("source") or {}).get("name", "Unknown"),
                    url=a.get("url") or "",
                    published_at=a.get("publishedAt") or "",
                    summary=a.get("description") or "",
                )
                for a in articles
                if a.get("title")
            ]
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            await telemetry_hub.update_api_status("newsapi", "error", latency_ms, str(exc))
            return []
