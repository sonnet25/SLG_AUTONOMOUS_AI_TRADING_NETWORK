"""Automated test suite for SLG Autonomous AI Trading Network."""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import unittest
from datetime import datetime, timezone

os.environ["APP_ENV"] = "test"
os.environ["TRADING_MODE"] = "demo"
os.environ["CTRADER_ENVIRONMENT"] = "demo"
os.environ["BINANCE_ENVIRONMENT"] = "testnet"
os.environ["LIVE_TRADING_ENABLED"] = "false"

from fastapi.testclient import TestClient

from app.config.settings import reload_settings
from app.database.store import PersistentStore
from app.main import create_app
from app.market_data.indicators import classify_market_condition
from app.market_data.models import Candle, TickerSnapshot
from app.risk_management.safety_layer import deterministic_safety_layer
from app.security.auth import create_access_token, decode_access_token, hash_password, verify_password
from app.security.redaction import SecretRedactionFilter
from app.trading.mode_manager import AccountModeManager
from app.video_automation.engine import SLGLiveVideoEngine


class TestSLGSystem(unittest.TestCase):
    def test_demo_live_consistency_validation(self) -> None:
        os.environ["TRADING_MODE"] = "demo"
        os.environ["CTRADER_ENVIRONMENT"] = "demo"
        os.environ["BINANCE_ENVIRONMENT"] = "testnet"
        os.environ["LIVE_TRADING_ENABLED"] = "false"
        s = reload_settings()
        self.assertEqual(s.validate_mode_consistency(), [])

        # Mixing demo mode with live cTrader must fail validation
        os.environ["CTRADER_ENVIRONMENT"] = "live"
        s_bad = reload_settings()
        self.assertTrue(len(s_bad.validate_mode_consistency()) > 0)

        # Restore clean demo config
        os.environ["CTRADER_ENVIRONMENT"] = "demo"
        reload_settings()

    def test_auth_hashing_jwt_and_redaction(self) -> None:
        hashed = hash_password("StrongTestPass!2026", iterations=50_000)
        self.assertTrue(verify_password("StrongTestPass!2026", hashed))
        self.assertFalse(verify_password("WrongPass", hashed))

        token = create_access_token("admin", role="admin", expires_in_seconds=300)
        decoded = decode_access_token(token)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded["sub"], "admin")

        filt = SecretRedactionFilter(["sk-secret-123456"])
        record = logging.LogRecord("test", logging.INFO, "", 0, "Using key sk-secret-123456", (), None)
        filt.filter(record)
        self.assertNotIn("sk-secret-123456", record.msg)
        self.assertIn("***REDACTED***", record.msg)

    def test_persistent_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_url = f"sqlite:///{os.path.join(tmp, 'test.db')}"
            store = PersistentStore(database_url=db_url)
            self.assertEqual(store.health_check()["status"], "connected")
            store.set_state("mode", {"active": "demo"})
            self.assertEqual(store.get_state("mode")["active"], "demo")

            store.save_decision({"decision_id": "dec_1", "symbol": "BTCUSDT", "direction": "BUY", "status": "proposed"})
            self.assertEqual(len(store.get_decisions()), 1)

            store.save_risk_audit({"audit_id": "aud_1", "decision_id": "dec_1", "symbol": "BTCUSDT", "approved": True, "recommended_size": 0.01, "safety_passed": True, "reason": "ok"})
            self.assertEqual(len(store.get_risk_audits()), 1)

            store.save_trade({"trade_id": "trd_1", "broker": "binance", "account_mode": "demo", "symbol": "BTCUSDT", "direction": "BUY", "quantity": 0.01, "entry_price": 60000.0, "status": "open"})
            self.assertEqual(len(store.get_trades(status_filter="open")), 1)

    def test_market_indicators_and_quality(self) -> None:
        candles = [
            Candle(timestamp=datetime.now(timezone.utc), open=100 + i, high=102 + i, low=99 + i, close=101 + i, volume=1000)
            for i in range(30)
        ]
        ticker = TickerSnapshot(symbol="BTCUSDT", asset_class="crypto", source="binance:testnet", bid=129.9, ask=130.1, last=130.0, spread_bps=15.38, data_status="live")
        cond = classify_market_condition("BTCUSDT", "15m", candles, ticker)
        self.assertTrue(cond.quality_ok)
        self.assertEqual(cond.regime, "trending_up")
        self.assertIsNotNone(cond.rsi)
        self.assertIsNotNone(cond.atr)

    def test_deterministic_safety_layer(self) -> None:
        account_ok = {"available": True, "trading_permitted": True, "available_margin": 5000.0}
        proposal = {"symbol": "BTCUSDT", "direction": "BUY", "entry_price": 60000.0, "stop_loss": 59000.0, "take_profit": 62000.0}

        res_ok = deterministic_safety_layer.validate(proposal, 0.01, account_ok, [], False, False)
        self.assertTrue(res_ok.passed)

        # Missing Stop Loss must be blocked
        no_sl = {**proposal, "stop_loss": None}
        self.assertFalse(deterministic_safety_layer.validate(no_sl, 0.01, account_ok, [], False, False).passed)

        # Wrong-side Stop Loss for BUY must be blocked
        bad_sl = {**proposal, "stop_loss": 61000.0}
        self.assertFalse(deterministic_safety_layer.validate(bad_sl, 0.01, account_ok, [], False, False).passed)

        # Duplicate / averaging down must be blocked
        open_pos = [{"symbol": "BTCUSDT", "direction": "BUY", "status": "open"}]
        self.assertFalse(deterministic_safety_layer.validate(proposal, 0.01, account_ok, open_pos, False, False).passed)

        # Emergency shutdown must block
        self.assertFalse(deterministic_safety_layer.validate(proposal, 0.01, account_ok, [], True, False).passed)

    def test_mode_switching_requires_live_owner_auth(self) -> None:
        os.environ["TRADING_MODE"] = "live"
        os.environ["CTRADER_ENVIRONMENT"] = "live"
        os.environ["BINANCE_ENVIRONMENT"] = "production"
        os.environ["LIVE_TRADING_ENABLED"] = "true"
        reload_settings()

        mgr = AccountModeManager()
        report_no_auth = asyncio.run(mgr.initialize_from_env(owner_authorized_live=False))
        self.assertFalse(report_no_auth["ok"])
        self.assertEqual(mgr.active_mode, "halted_awaiting_owner_auth")

        # Restore demo
        os.environ["TRADING_MODE"] = "demo"
        os.environ["CTRADER_ENVIRONMENT"] = "demo"
        os.environ["BINANCE_ENVIRONMENT"] = "testnet"
        os.environ["LIVE_TRADING_ENABLED"] = "false"
        reload_settings()

    def test_video_stream_validation(self) -> None:
        ve = SLGLiveVideoEngine()
        self.assertFalse(ve.validate_stream_url("https://www.youtube.com/watch?v=12345", "hls")["compatible"])
        self.assertTrue(ve.validate_stream_url("https://example.com/live/stream.m3u8", "hls")["compatible"])
        self.assertTrue(ve.validate_stream_url("rtsp://camera.local:554/stream", "rtsp")["compatible"])

    def test_fastapi_endpoints_and_websocket(self) -> None:
        os.environ["ADMIN_USERNAME"] = "admin"
        os.environ["ADMIN_PASSWORD_HASH"] = hash_password("TestAdmin!123", iterations=50_000)
        reload_settings()
        app = create_app()
        with TestClient(app) as client:
            r_health = client.get("/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertEqual(r_health.json()["trading_mode"], "demo")

            r_login = client.post("/api/auth/login", json={"username": "admin", "password": "TestAdmin!123"})
            self.assertEqual(r_login.status_code, 200)
            token = r_login.json()["access_token"]

            r_ov = client.get("/api/overview")
            self.assertEqual(r_ov.status_code, 200)
            self.assertEqual(client.get("/api/agents").status_code, 200)
            self.assertEqual(client.get("/api/video").status_code, 200)

            r_shutdown = client.post("/api/admin/emergency-shutdown", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(r_shutdown.status_code, 200)
            self.assertTrue(r_shutdown.json()["emergency_shutdown"])

            r_resume = client.post("/api/admin/resume", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(r_resume.status_code, 200)
            self.assertFalse(r_resume.json()["emergency_shutdown"])

            with client.websocket_connect("/ws/telemetry") as ws:
                snap = ws.receive_json()
                self.assertEqual(snap["type"], "snapshot")
                self.assertIn("stages", snap)


if __name__ == "__main__":
    unittest.main()
