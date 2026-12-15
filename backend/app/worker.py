"""Standalone background worker entrypoint for Render paid persistent workers."""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.config.settings import get_settings
from app.main import _telegram_loop, _trading_loop, _video_loop
from app.security.redaction import configure_logging
from app.trading.mode_manager import account_mode_manager

logger = logging.getLogger("slg.worker")


async def run_worker(role: str) -> None:
    s = get_settings()
    configure_logging(s.LOG_LEVEL, s.secret_values())
    stop_event = asyncio.Event()
    logger.info("Starting SLG dedicated worker role=%s", role)

    if role == "trading":
        await account_mode_manager.initialize_from_env()
        await _trading_loop(stop_event)
    elif role == "video":
        await _video_loop(stop_event)
    elif role == "telegram":
        await _telegram_loop(stop_event)
    else:
        await account_mode_manager.initialize_from_env()
        await asyncio.gather(
            _trading_loop(stop_event),
            _video_loop(stop_event),
            _telegram_loop(stop_event),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SLG Persistent Worker")
    parser.add_argument("--role", choices=["trading", "video", "telegram", "all"], default="all")
    args = parser.parse_args()
    asyncio.run(run_worker(args.role))
