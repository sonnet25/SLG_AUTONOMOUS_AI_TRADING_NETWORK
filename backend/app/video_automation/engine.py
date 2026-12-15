"""SLG Live Video Automation Engine — independent FFmpeg/OpenCV stream processor."""

from __future__ import annotations

import asyncio
import base64
import os
import shutil
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

try:
    import cv2
except ImportError:
    cv2 = None
import httpx

from app.config.settings import get_settings
from app.monitoring.telemetry import telemetry_hub
from app.telegram.bot import telegram_service


class SLGLiveVideoEngine:
    """Processes HLS/RTSP/HTTP live video streams independently from the trading engine."""

    UNSUPPORTED_WATCH_HOSTS = {"youtube.com", "www.youtube.com", "youtu.be", "twitch.tv", "www.twitch.tv", "vimeo.com"}

    def __init__(self) -> None:
        self.state: str = "disabled"  # live | processing | disconnected | disabled | incompatible
        self.last_frame_jpeg: Optional[bytes] = None
        self.last_frame_at: Optional[str] = None
        self.last_ai_analysis: Optional[str] = None
        self.error_detail: Optional[str] = None
        self.logs: List[Dict[str, Any]] = []
        self._running: bool = False
        self._alerted_disconnect: bool = False

    def _add_log(self, level: str, message: str) -> None:
        self.logs.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "message": message,
        })
        if len(self.logs) > 100:
            self.logs = self.logs[-100:]

    def validate_stream_url(self, url: str, source_type: str) -> Dict[str, Any]:
        if not url:
            return {"compatible": False, "reason": "LIVE_VIDEO_SOURCE_URL is empty."}
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https", "rtsp", "rtsps"}:
            return {"compatible": False, "reason": f"Unsupported stream scheme '{parsed.scheme}'."}
        host = (parsed.hostname or "").lower()
        if host in self.UNSUPPORTED_WATCH_HOSTS and not url.endswith(".m3u8"):
            return {
                "compatible": False,
                "reason": "Browser watch URLs (YouTube/Twitch/Vimeo) are not direct HLS/RTSP media streams.",
            }
        if source_type == "rtsp" and parsed.scheme not in {"rtsp", "rtsps"}:
            return {"compatible": False, "reason": "LIVE_VIDEO_SOURCE_TYPE=rtsp requires an rtsp:// URL."}
        return {"compatible": True, "reason": "Stream URL format compatible."}

    async def process_once(self) -> None:
        s = get_settings()
        if not s.LIVE_VIDEO_ENABLED:
            self.state = "disabled"
            await telemetry_hub.update_stage("video_processing", "disabled", "Video automation disabled via env")
            return

        check = self.validate_stream_url(s.LIVE_VIDEO_SOURCE_URL, s.LIVE_VIDEO_SOURCE_TYPE)
        if not check["compatible"]:
            self.state = "incompatible" if s.LIVE_VIDEO_SOURCE_URL else "disconnected"
            self.error_detail = check["reason"]
            await telemetry_hub.update_stage("video_processing", self.state, check["reason"])
            return

        os.makedirs(s.VIDEO_STORAGE_PATH, exist_ok=True)
        self.state = "processing"
        await telemetry_hub.update_stage("video_processing", "processing", f"Reading {s.LIVE_VIDEO_TITLE}")

        frame_bytes = await asyncio.to_thread(self._capture_single_frame_opencv, s.LIVE_VIDEO_SOURCE_URL)
        if frame_bytes is None:
            self.state = "disconnected"
            self.error_detail = "Failed to decode frame from live video stream."
            self._add_log("ERROR", self.error_detail)
            await telemetry_hub.update_stage("video_processing", "disconnected", self.error_detail)
            if not self._alerted_disconnect:
                self._alerted_disconnect = True
                await telegram_service.send_alert(f"VIDEO STREAM DISCONNECTED: {s.LIVE_VIDEO_TITLE}\n{self.error_detail}")
            return

        self._alerted_disconnect = False
        self.last_frame_jpeg = frame_bytes
        self.last_frame_at = datetime.now(timezone.utc).isoformat()
        self.state = "live"
        self.error_detail = None
        self._add_log("INFO", "Extracted live video frame successfully.")
        await telemetry_hub.update_stage("video_processing", "live", f"Live preview active ({s.LIVE_VIDEO_TITLE})")

        if s.LIVE_VIDEO_AI_ANALYSIS_ENABLED and s.GEMINI_API_KEY:
            await self._analyze_frame_gemini(frame_bytes, s.GEMINI_API_KEY, s.GEMINI_MODEL)

    @staticmethod
    def _capture_single_frame_opencv(url: str) -> Optional[bytes]:
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            return None
        try:
            ok, frame = cap.read()
            if not ok or frame is None:
                return None
            ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            return buf.tobytes() if ok_enc else None
        finally:
            cap.release()

    async def _analyze_frame_gemini(self, jpeg_bytes: bytes, api_key: str, model: str) -> None:
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post(
                    url,
                    params={"key": api_key},
                    json={
                        "contents": [{
                            "role": "user",
                            "parts": [
                                {"text": "Summarize any visible market ticker, news headline, or chart context in 2 concise sentences."},
                                {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
                            ],
                        }]
                    },
                )
            if r.status_code == 200:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                self.last_ai_analysis = "".join(p.get("text", "") for p in parts).strip()
        except Exception as exc:
            self._add_log("WARN", f"AI video frame analysis failed: {exc}")

    def get_status(self) -> Dict[str, Any]:
        s = get_settings()
        ffmpeg_installed = shutil.which("ffmpeg") is not None
        return {
            "enabled": s.LIVE_VIDEO_ENABLED,
            "title": s.LIVE_VIDEO_TITLE,
            "source_type": s.LIVE_VIDEO_SOURCE_TYPE,
            "source_configured": bool(s.LIVE_VIDEO_SOURCE_URL),
            "state": self.state,
            "ffmpeg_available": ffmpeg_installed,
            "ai_analysis_enabled": s.LIVE_VIDEO_AI_ANALYSIS_ENABLED,
            "frame_interval_seconds": s.LIVE_VIDEO_FRAME_INTERVAL_SECONDS,
            "last_frame_at": self.last_frame_at,
            "last_ai_analysis": self.last_ai_analysis,
            "error_detail": self.error_detail,
            "has_preview_frame": self.last_frame_jpeg is not None,
            "recent_logs": self.logs[-15:],
        }


video_engine = SLGLiveVideoEngine()
