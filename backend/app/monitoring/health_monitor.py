from datetime import datetime, timezone
from typing import Any


class HealthMonitor:
    def __init__(self) -> None:
        self.started_at = datetime.now(timezone.utc)
        self.components: dict[str, dict[str, Any]] = {}
        self.recent_errors: list[dict[str, str]] = []

    def update_status(self, component: str, status: str, detail: str = "") -> None:
        self.components[component] = {
            "status": status,
            "detail": detail,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def record_error(self, component: str, error: str) -> None:
        self.recent_errors.insert(
            0,
            {
                "component": component,
                "error": error[:500],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.recent_errors = self.recent_errors[:50]

    def snapshot(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at.isoformat(),
            "uptime_seconds": int((datetime.now(timezone.utc) - self.started_at).total_seconds()),
            "components": self.components,
            "recent_errors": self.recent_errors[:15],
        }


health_monitor = HealthMonitor()
