"""SQLAlchemy 2.0 ORM models for SLG Autonomous AI Trading Network."""

from __future__ import annotations

from datetime import datetime, timezone

try:
    from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

    SQLALCHEMY_AVAILABLE = True

    class Base(DeclarativeBase):
        pass

    class SystemStateORM(Base):
        __tablename__ = "slg_system_state"
        key: Mapped[str] = mapped_column(String(128), primary_key=True)
        value_json: Mapped[str] = mapped_column(Text, nullable=False)
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
        )

    class AIAnalysisLogORM(Base):
        __tablename__ = "slg_ai_analysis_logs"
        id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        agent_name: Mapped[str] = mapped_column(String(64), index=True)
        provider: Mapped[str] = mapped_column(String(32))
        model: Mapped[str] = mapped_column(String(64))
        symbol: Mapped[str] = mapped_column(String(32), index=True)
        status: Mapped[str] = mapped_column(String(32))
        latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
        estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
        summary: Mapped[str] = mapped_column(Text)
        raw_json: Mapped[str] = mapped_column(Text)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
        )

    class DecisionRecordORM(Base):
        __tablename__ = "slg_decisions"
        decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
        symbol: Mapped[str] = mapped_column(String(32), index=True)
        direction: Mapped[str] = mapped_column(String(16))
        entry_price: Mapped[float] = mapped_column(Float, nullable=True)
        stop_loss: Mapped[float] = mapped_column(Float, nullable=True)
        take_profit: Mapped[float] = mapped_column(Float, nullable=True)
        position_size: Mapped[float] = mapped_column(Float, default=0.0)
        risk_reward: Mapped[float] = mapped_column(Float, default=0.0)
        strategy: Mapped[str] = mapped_column(String(128))
        timeframe: Mapped[str] = mapped_column(String(16))
        status: Mapped[str] = mapped_column(String(32), index=True)
        payload_json: Mapped[str] = mapped_column(Text)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
        )

    class RiskAuditLogORM(Base):
        __tablename__ = "slg_risk_audits"
        audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
        decision_id: Mapped[str] = mapped_column(String(64), index=True)
        symbol: Mapped[str] = mapped_column(String(32))
        approved: Mapped[bool] = mapped_column(Boolean, default=False)
        recommended_size: Mapped[float] = mapped_column(Float, default=0.0)
        safety_passed: Mapped[bool] = mapped_column(Boolean, default=False)
        reason: Mapped[str] = mapped_column(Text)
        payload_json: Mapped[str] = mapped_column(Text)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
        )

    class TradeRecordORM(Base):
        __tablename__ = "slg_trades"
        trade_id: Mapped[str] = mapped_column(String(64), primary_key=True)
        broker: Mapped[str] = mapped_column(String(32))
        account_mode: Mapped[str] = mapped_column(String(16))
        symbol: Mapped[str] = mapped_column(String(32), index=True)
        direction: Mapped[str] = mapped_column(String(16))
        quantity: Mapped[float] = mapped_column(Float)
        entry_price: Mapped[float] = mapped_column(Float)
        stop_loss: Mapped[float] = mapped_column(Float, nullable=True)
        take_profit: Mapped[float] = mapped_column(Float, nullable=True)
        exit_price: Mapped[float] = mapped_column(Float, nullable=True)
        pnl: Mapped[float] = mapped_column(Float, default=0.0)
        status: Mapped[str] = mapped_column(String(32), index=True)
        payload_json: Mapped[str] = mapped_column(Text)
        opened_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
        )
        closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

except ImportError:
    SQLALCHEMY_AVAILABLE = False
    Base = None  # type: ignore
