from typing import Any
import httpx

from app.config.settings import get_settings
from app.monitoring.health_monitor import health_monitor


class NewsAPIClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = "https://newsapi.org/v2"

    @property
    def configured(self) -> bool:
        return bool(self.settings.NEWSAPI_API_KEY)

    async def get_macro_headlines(
        self, query: str = "Federal Reserve OR inflation OR crude oil OR gold OR forex OR bitcoin"
    ) -> list[dict[str, Any]]:
        if not self.configured:
            health_monitor.update_status("newsapi", "UNCONFIGURED", "API key not set")
            return []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{self.base_url}/everything",
                    params={
                        "q": query,
                        "language": "en",
                        "sortBy": "publishedAt",
                        "pageSize": 20,
                        "apiKey": self.settings.NEWSAPI_API_KEY,
                    },
                )
                data = r.json()
                if data.get("status") != "ok":
                    health_monitor.update_status("newsapi", "DEGRADED", data.get("message", "API error"))
                    return []
                articles = data.get("articles", [])
                health_monitor.update_status("newsapi", "ONLINE", f"Loaded {len(articles)} headlines")
                return [
                    {
                        "title": a.get("title", ""),
                        "summary": a.get("description", ""),
                        "source": (a.get("source") or {}).get("name", "newsapi"),
                        "url": a.get("url", ""),
                        "published_at": a.get("publishedAt", ""),
                    }
                    for a in articles
                ]
        except Exception as exc:
            health_monitor.update_status("newsapi", "ERROR", str(exc))
            return []
