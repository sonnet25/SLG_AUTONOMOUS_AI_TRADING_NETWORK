from datetime import datetime, timedelta, timezone
from typing import Any
import httpx

from app.config.settings import get_settings
from app.monitoring.health_monitor import health_monitor


class FinnhubClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = "https://finnhub.io/api/v1"

    @property
    def configured(self) -> bool:
        return bool(self.settings.FINNHUB_API_KEY)

    async def get_market_news(self, category: str = "forex") -> list[dict[str, Any]]:
        if not self.configured:
            health_monitor.update_status("finnhub", "UNCONFIGURED", "API key not set")
            return []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{self.base_url}/news",
                    params={"category": category, "token": self.settings.FINNHUB_API_KEY},
                )
                r.raise_for_status()
                items = r.json()[:20]
                health_monitor.update_status("finnhub", "ONLINE", f"Loaded {len(items)} {category} articles")
                return [
                    {
                        "title": item.get("headline", ""),
                        "summary": item.get("summary", ""),
                        "source": item.get("source", "finnhub"),
                        "url": item.get("url", ""),
                        "published_at": datetime.fromtimestamp(
                            item.get("datetime", 0), tz=timezone.utc
                        ).isoformat(),
                    }
                    for item in items
                ]
        except Exception as exc:
            health_monitor.update_status("finnhub", "ERROR", str(exc))
            return []

    async def get_economic_calendar(self) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        today = datetime.now(timezone.utc).date()
        end = today + timedelta(days=2)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{self.base_url}/calendar/economic",
                    params={
                        "from": today.isoformat(),
                        "to": end.isoformat(),
                        "token": self.settings.FINNHUB_API_KEY,
                    },
                )
                if r.status_code != 200:
                    return []
                data = r.json()
                return data.get("economicCalendar", [])[:25]
        except Exception:
            return []
