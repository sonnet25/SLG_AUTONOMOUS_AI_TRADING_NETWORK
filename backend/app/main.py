"""FastAPI application entrypoint with lifespan-managed autonomous background workers."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config.settings import get_settings
from app.database.store import get_store
from app.decision_engine.engine import decision_engine
from app.market_data.service import WATCHLIST, market_data_service
from app.risk_management.ai_risk_engine import risk_engine
from app.security.redaction import configure_logging
from app.telegram.bot import telegram_service
from app.trade_management.manager import trade_manager
from app.trading.mode_manager import account_mode_manager
from app.video_automation.engine import video_engine

logger = logging.getLogger("slg.main")


async def _trading_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await market_data_service.scan_all_markets()
            if account_mode_manager.accepting_new_orders and not account_mode_manager.emergency_shutdown:
                for item in WATCHLIST:
                    await decision_engine.evaluate_symbol(item["symbol"])
            await trade_manager.manage_open_positions()
        except Exception as exc:
            logger.error("Trading loop error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=60.0)
        except asyncio.TimeoutError:
            pass


async def _video_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await video_engine.process_once()
        except Exception as exc:
            logger.error("Video loop error: %s", exc)
        interval = max(1, get_settings().LIVE_VIDEO_FRAME_INTERVAL_SECONDS)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=float(interval))
        except asyncio.TimeoutError:
            pass


async def _telegram_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await telegram_service.poll_once()
        except Exception as exc:
            logger.error("Telegram loop error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.secret_values())
    startup = settings.validate_startup()
    for warn in startup["warnings"]:
        logger.warning("Startup warning: %s", warn)
    for err in startup["errors"]:
        logger.error("Startup error: %s", err)

    get_store()
    risk_engine.sync_from_store()
    account_mode_manager.sync_from_store()
    await account_mode_manager.initialize_from_env()

    stop_event = asyncio.Event()
    tasks: List[asyncio.Task] = []
    if settings.APP_ENV != "test":
        tasks = [
            asyncio.create_task(_trading_loop(stop_event)),
            asyncio.create_task(_video_loop(stop_event)),
            asyncio.create_task(_telegram_loop(stop_event)),
        ]
    try:
        yield
    finally:
        stop_event.set()
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SLG Autonomous AI Trading Network",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
