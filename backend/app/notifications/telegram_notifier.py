import logging
import httpx

from app.config.settings import get_settings

logger = logging.getLogger("slg.telegram")


class TelegramNotifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.TELEGRAM_BOT_TOKEN and self.settings.TELEGRAM_CHAT_ID)

    async def send(self, text: str) -> bool:
        if not self.configured:
            return False
        url = f"https://api.telegram.org/bot{self.settings.TELEGRAM_BOT_TOKEN}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "chat_id": self.settings.TELEGRAM_CHAT_ID,
                        "text": text[:4000],
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                return resp.status_code == 200
        except Exception as exc:
            logger.warning("Telegram notification failed: %s", exc)
            return False
