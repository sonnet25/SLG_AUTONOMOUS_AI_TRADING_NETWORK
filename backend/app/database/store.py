"""Persistent database store supporting PostgreSQL (SQLAlchemy) and SQLite."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config.settings import get_settings
from app.database.models import SQLALCHEMY_AVAILABLE

if SQLALCHEMY_AVAILABLE:
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.database.models import (
        AIAnalysisLogORM,
        Base,
        DecisionRecordORM,
        RiskAuditLogORM,
        SystemStateORM,
        TradeRecordORM,
    )


class PersistentStore:
    """Thread-safe persistence layer for state, AI logs, decisions, risk audits, and trades."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        settings = get_settings()
        self.database_url = database_url or settings.DATABASE_URL or "sqlite:///./slg_local_state.db"
        self._lock = threading.Lock()
        self._use_sqlalchemy = False
        self._engine = None
        self._SessionLocal = None
        self._sqlite_path = self._extract_sqlite_path(self.database_url)

        if SQLALCHEMY_AVAILABLE and not self.database_url.startswith("sqlite_fallback://"):
            try:
                connect_args = {"check_same_thread": False} if self.database_url.startswith("sqlite") else {}
                self._engine = create_engine(self.database_url, pool_pre_ping=True, connect_args=connect_args)
                Base.metadata.create_all(bind=self._engine)
                self._SessionLocal = sessionmaker(bind=self._engine, autocommit=False, autoflush=False)
                self._use_sqlalchemy = True
            except Exception:
                self._use_sqlalchemy = False

        if not self._use_sqlalchemy:
            self._init_sqlite_fallback()

    @staticmethod
    def _extract_sqlite_path(url: str) -> str:
        if url.startswith("sqlite:///"):
            return url.replace("sqlite:///", "", 1)
        return "./slg_local_state.db"

    def _init_sqlite_fallback(self) -> None:
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path, check_same_thread=False)
            try:
                cur = conn.cursor()
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS slg_system_state (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS slg_ai_analysis_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, agent_name TEXT, provider TEXT, model TEXT, symbol TEXT, status TEXT, latency_ms REAL, estimated_cost_usd REAL, summary TEXT, raw_json TEXT, created_at TEXT)"
                )
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS slg_decisions (decision_id TEXT PRIMARY KEY, symbol TEXT, direction TEXT, entry_price REAL, stop_loss REAL, take_profit REAL, position_size REAL, risk_reward REAL, strategy TEXT, timeframe TEXT, status TEXT, payload_json TEXT, created_at TEXT)"
                )
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS slg_risk_audits (audit_id TEXT PRIMARY KEY, decision_id TEXT, symbol TEXT, approved INTEGER, recommended_size REAL, safety_passed INTEGER, reason TEXT, payload_json TEXT, created_at TEXT)"
                )
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS slg_trades (trade_id TEXT PRIMARY KEY, broker TEXT, account_mode TEXT, symbol TEXT, direction TEXT, quantity REAL, entry_price REAL, stop_loss REAL, take_profit REAL, exit_price REAL, pnl REAL, status TEXT, payload_json TEXT, opened_at TEXT, closed_at TEXT)"
                )
                conn.commit()
            finally:
                conn.close()

    def health_check(self) -> Dict[str, Any]:
        try:
            if self._use_sqlalchemy and self._engine is not None:
                with self._engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                return {"status": "connected", "engine": "sqlalchemy", "backend": self.database_url.split("://")[0]}
            with self._lock:
                conn = sqlite3.connect(self._sqlite_path)
                conn.execute("SELECT 1")
                conn.close()
            return {"status": "connected", "engine": "sqlite3", "backend": "sqlite"}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def set_state(self, key: str, value: Any) -> None:
        now = datetime.now(timezone.utc)
        encoded = json.dumps(value, default=str)
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                row = db.get(SystemStateORM, key)
                if row:
                    row.value_json = encoded
                    row.updated_at = now
                else:
                    db.add(SystemStateORM(key=key, value_json=encoded, updated_at=now))
                db.commit()
            return
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                conn.execute(
                    "INSERT INTO slg_system_state (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                    (key, encoded, now.isoformat()),
                )
                conn.commit()
            finally:
                conn.close()

    def get_state(self, key: str, default: Any = None) -> Any:
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                row = db.get(SystemStateORM, key)
                return json.loads(row.value_json) if row else default
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                cur = conn.execute("SELECT value_json FROM slg_system_state WHERE key = ?", (key,))
                row = cur.fetchone()
                return json.loads(row[0]) if row else default
            finally:
                conn.close()

    def log_ai_analysis(self, entry: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        raw = json.dumps(entry, default=str)
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                db.add(
                    AIAnalysisLogORM(
                        agent_name=entry.get("agent_name", ""),
                        provider=entry.get("provider", ""),
                        model=entry.get("model", ""),
                        symbol=entry.get("symbol", ""),
                        status=entry.get("status", "unknown"),
                        latency_ms=float(entry.get("latency_ms", 0.0) or 0.0),
                        estimated_cost_usd=float(entry.get("estimated_cost_usd", 0.0) or 0.0),
                        summary=str(entry.get("summary", ""))[:2000],
                        raw_json=raw,
                        created_at=now,
                    )
                )
                db.commit()
            return
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                conn.execute(
                    "INSERT INTO slg_ai_analysis_logs (agent_name, provider, model, symbol, status, latency_ms, estimated_cost_usd, summary, raw_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        entry.get("agent_name", ""),
                        entry.get("provider", ""),
                        entry.get("model", ""),
                        entry.get("symbol", ""),
                        entry.get("status", "unknown"),
                        float(entry.get("latency_ms", 0.0) or 0.0),
                        float(entry.get("estimated_cost_usd", 0.0) or 0.0),
                        str(entry.get("summary", ""))[:2000],
                        raw,
                        now.isoformat(),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def get_ai_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                rows = db.query(AIAnalysisLogORM).order_by(AIAnalysisLogORM.id.desc()).limit(limit).all()
                return [json.loads(r.raw_json) for r in rows]
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                cur = conn.execute("SELECT raw_json FROM slg_ai_analysis_logs ORDER BY id DESC LIMIT ?", (limit,))
                return [json.loads(r[0]) for r in cur.fetchall()]
            finally:
                conn.close()

    def save_decision(self, decision: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        raw = json.dumps(decision, default=str)
        did = decision["decision_id"]
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                row = db.get(DecisionRecordORM, did)
                if row:
                    row.status = decision.get("status", row.status)
                    row.payload_json = raw
                else:
                    db.add(
                        DecisionRecordORM(
                            decision_id=did,
                            symbol=decision.get("symbol", ""),
                            direction=decision.get("direction", "NO_TRADE"),
                            entry_price=decision.get("entry_price"),
                            stop_loss=decision.get("stop_loss"),
                            take_profit=decision.get("take_profit"),
                            position_size=float(decision.get("position_size", 0.0) or 0.0),
                            risk_reward=float(decision.get("risk_reward", 0.0) or 0.0),
                            strategy=decision.get("strategy", ""),
                            timeframe=decision.get("timeframe", ""),
                            status=decision.get("status", "pending"),
                            payload_json=raw,
                            created_at=now,
                        )
                    )
                db.commit()
            return
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                conn.execute(
                    "INSERT INTO slg_decisions (decision_id, symbol, direction, entry_price, stop_loss, take_profit, position_size, risk_reward, strategy, timeframe, status, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(decision_id) DO UPDATE SET status=excluded.status, payload_json=excluded.payload_json",
                    (
                        did,
                        decision.get("symbol", ""),
                        decision.get("direction", "NO_TRADE"),
                        decision.get("entry_price"),
                        decision.get("stop_loss"),
                        decision.get("take_profit"),
                        float(decision.get("position_size", 0.0) or 0.0),
                        float(decision.get("risk_reward", 0.0) or 0.0),
                        decision.get("strategy", ""),
                        decision.get("timeframe", ""),
                        decision.get("status", "pending"),
                        raw,
                        now.isoformat(),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def get_decisions(self, limit: int = 50) -> List[Dict[str, Any]]:
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                rows = db.query(DecisionRecordORM).order_by(DecisionRecordORM.created_at.desc()).limit(limit).all()
                return [json.loads(r.payload_json) for r in rows]
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                cur = conn.execute("SELECT payload_json FROM slg_decisions ORDER BY created_at DESC LIMIT ?", (limit,))
                return [json.loads(r[0]) for r in cur.fetchall()]
            finally:
                conn.close()

    def save_risk_audit(self, audit: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        raw = json.dumps(audit, default=str)
        aid = audit["audit_id"]
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                db.add(
                    RiskAuditLogORM(
                        audit_id=aid,
                        decision_id=audit.get("decision_id", ""),
                        symbol=audit.get("symbol", ""),
                        approved=bool(audit.get("approved", False)),
                        recommended_size=float(audit.get("recommended_size", 0.0) or 0.0),
                        safety_passed=bool(audit.get("safety_passed", False)),
                        reason=audit.get("reason", ""),
                        payload_json=raw,
                        created_at=now,
                    )
                )
                db.commit()
            return
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO slg_risk_audits (audit_id, decision_id, symbol, approved, recommended_size, safety_passed, reason, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        aid,
                        audit.get("decision_id", ""),
                        audit.get("symbol", ""),
                        1 if audit.get("approved") else 0,
                        float(audit.get("recommended_size", 0.0) or 0.0),
                        1 if audit.get("safety_passed") else 0,
                        audit.get("reason", ""),
                        raw,
                        now.isoformat(),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def get_risk_audits(self, limit: int = 50) -> List[Dict[str, Any]]:
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                rows = db.query(RiskAuditLogORM).order_by(RiskAuditLogORM.created_at.desc()).limit(limit).all()
                return [json.loads(r.payload_json) for r in rows]
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                cur = conn.execute("SELECT payload_json FROM slg_risk_audits ORDER BY created_at DESC LIMIT ?", (limit,))
                return [json.loads(r[0]) for r in cur.fetchall()]
            finally:
                conn.close()

    def save_trade(self, trade: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        raw = json.dumps(trade, default=str)
        tid = trade["trade_id"]
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                row = db.get(TradeRecordORM, tid)
                if row:
                    row.stop_loss = trade.get("stop_loss", row.stop_loss)
                    row.take_profit = trade.get("take_profit", row.take_profit)
                    row.exit_price = trade.get("exit_price", row.exit_price)
                    row.pnl = float(trade.get("pnl", row.pnl) or 0.0)
                    row.status = trade.get("status", row.status)
                    row.payload_json = raw
                    if trade.get("status") == "closed" and row.closed_at is None:
                        row.closed_at = now
                else:
                    db.add(
                        TradeRecordORM(
                            trade_id=tid,
                            broker=trade.get("broker", ""),
                            account_mode=trade.get("account_mode", "demo"),
                            symbol=trade.get("symbol", ""),
                            direction=trade.get("direction", ""),
                            quantity=float(trade.get("quantity", 0.0) or 0.0),
                            entry_price=float(trade.get("entry_price", 0.0) or 0.0),
                            stop_loss=trade.get("stop_loss"),
                            take_profit=trade.get("take_profit"),
                            exit_price=trade.get("exit_price"),
                            pnl=float(trade.get("pnl", 0.0) or 0.0),
                            status=trade.get("status", "open"),
                            payload_json=raw,
                            opened_at=now,
                        )
                    )
                db.commit()
            return
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                conn.execute(
                    "INSERT INTO slg_trades (trade_id, broker, account_mode, symbol, direction, quantity, entry_price, stop_loss, take_profit, exit_price, pnl, status, payload_json, opened_at, closed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(trade_id) DO UPDATE SET stop_loss=excluded.stop_loss, take_profit=excluded.take_profit, exit_price=excluded.exit_price, pnl=excluded.pnl, status=excluded.status, payload_json=excluded.payload_json, closed_at=excluded.closed_at",
                    (
                        tid,
                        trade.get("broker", ""),
                        trade.get("account_mode", "demo"),
                        trade.get("symbol", ""),
                        trade.get("direction", ""),
                        float(trade.get("quantity", 0.0) or 0.0),
                        float(trade.get("entry_price", 0.0) or 0.0),
                        trade.get("stop_loss"),
                        trade.get("take_profit"),
                        trade.get("exit_price"),
                        float(trade.get("pnl", 0.0) or 0.0),
                        trade.get("status", "open"),
                        raw,
                        now.isoformat(),
                        now.isoformat() if trade.get("status") == "closed" else None,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def get_trades(self, status_filter: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        if self._use_sqlalchemy and self._SessionLocal is not None:
            with self._SessionLocal() as db:
                q = db.query(TradeRecordORM)
                if status_filter:
                    q = q.filter(TradeRecordORM.status == status_filter)
                rows = q.order_by(TradeRecordORM.opened_at.desc()).limit(limit).all()
                return [json.loads(r.payload_json) for r in rows]
        with self._lock:
            conn = sqlite3.connect(self._sqlite_path)
            try:
                if status_filter:
                    cur = conn.execute(
                        "SELECT payload_json FROM slg_trades WHERE status = ? ORDER BY opened_at DESC LIMIT ?",
                        (status_filter, limit),
                    )
                else:
                    cur = conn.execute("SELECT payload_json FROM slg_trades ORDER BY opened_at DESC LIMIT ?", (limit,))
                return [json.loads(r[0]) for r in cur.fetchall()]
            finally:
                conn.close()


_store_instance: Optional[PersistentStore] = None


def get_store() -> PersistentStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = PersistentStore()
    return _store_instance
