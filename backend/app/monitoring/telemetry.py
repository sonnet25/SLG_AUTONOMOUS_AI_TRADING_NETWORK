"""Real-time telemetry hub and WebSocket broadcaster for SLG AI Command Center."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Set

from fastapi import WebSocket


class TelemetryHub:
    """Tracks real backend activity stages and broadcasts updates via WebSocket."""

    STAGES = (
        "agent_availability",
        "market_data_collection",
        "ai_analysis",
        "decision_processing",
        "risk_validation",
        "trading_execution",
        "video_processing",
        "api_connectivity",
    )

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._events: Deque[Dict[str, Any]] = deque(maxlen=200)
        self._stage_state: Dict[str, Dict[str, Any]] = {
            stage: {
                "stage": stage,
                "status": "idle",
                "detail": "Initialized",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            for stage in self.STAGES
        }
        self._api_status: Dict[str, Dict[str, Any]] = {}

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        await websocket.send_text(
            json.dumps({
                "type": "snapshot",
                "stages": self._stage_state,
                "api_status": self._api_status,
                "recent_events": list(self._events)[-25:],
            })
        )

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def update_stage(self, stage: str, status: str, detail: str, metadata: Dict[str, Any] | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "stage": stage,
            "status": status,
            "detail": detail,
            "metadata": metadata or {},
            "updated_at": now,
        }
        self._stage_state[stage] = payload
        event = {"type": "stage_update", **payload}
        self._events.append(event)
        await self._broadcast(event)

    async def update_api_status(self, provider: str, status: str, latency_ms: float | None = None, detail: str = "") -> None:
        now = datetime.now(timezone.utc).isoformat()
        entry = {
            "provider": provider,
            "status": status,
            "latency_ms": round(latency_ms, 2) if latency_ms is not None else None,
            "detail": detail,
            "checked_at": now,
        }
        self._api_status[provider] = entry
        await self._broadcast({"type": "api_status", **entry})

    async def emit_event(self, event_type: str, data: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        event = {"type": event_type, "timestamp": now, "data": data}
        self._events.append(event)
        await self._broadcast(event)

    async def _broadcast(self, message: Dict[str, Any]) -> None:
        if not self._connections:
            return
        encoded = json.dumps(message, default=str)
        async with self._lock:
            targets = list(self._connections)
        dead: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(encoded)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.discard(ws)

    def get_snapshot(self) -> Dict[str, Any]:
        return {
            "stages": dict(self._stage_state),
            "api_status": dict(self._api_status),
            "recent_events": list(self._events)[-50:],
            "connected_clients": len(self._connections),
        }


telemetry_hub = TelemetryHub()
