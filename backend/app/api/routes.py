"""FastAPI REST & WebSocket routes for SLG AI Command Center."""

from __future__ import annotations

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.ai_agents.router import ai_router
from app.config.settings import get_settings, reload_settings
from app.database.store import get_store
from app.decision_engine.engine import decision_engine
from app.market_data.service import market_data_service
from app.monitoring.telemetry import telemetry_hub
from app.risk_management.ai_risk_engine import risk_engine
from app.security.auth import authenticate_admin, get_current_admin
from app.telegram.bot import telegram_service
from app.trade_management.manager import trade_manager
from app.trading.mode_manager import account_mode_manager
from app.video_automation.engine import video_engine

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class LiveAuthRequest(BaseModel):
    confirm_live: bool = False


class RejectRequest(BaseModel):
    reason: str = "Rejected by admin"


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    s = get_settings()
    db_health = get_store().health_check()
    startup_check = s.validate_startup()
    return {
        "status": "ok" if startup_check["valid"] and db_health["status"] == "connected" else "degraded",
        "app": s.APP_NAME,
        "trading_mode": account_mode_manager.active_mode,
        "database": db_health,
        "config_valid": startup_check["valid"],
        "config_errors": startup_check["errors"],
    }


@router.post("/api/auth/login")
async def login(payload: LoginRequest) -> Dict[str, Any]:
    token = authenticate_admin(payload.username, payload.password)
    if not token:
        raise HTTPException(status_code=401, detail="Invalid credentials or ADMIN_PASSWORD_HASH not configured")
    return {"access_token": token, "token_type": "bearer", "username": payload.username}


@router.get("/api/overview")
async def get_overview() -> Dict[str, Any]:
    s = get_settings()
    trades = get_store().get_trades(limit=200)
    open_positions = [t for t in trades if t.get("status") == "open"]
    closed_trades = [t for t in trades if t.get("status") == "closed"]
    total_pnl = round(sum(float(t.get("pnl", 0.0) or 0.0) for t in trades), 4)
    wins = sum(1 for t in closed_trades if float(t.get("pnl", 0.0) or 0.0) > 0)
    win_rate = round((wins / len(closed_trades)) * 100.0, 2) if closed_trades else 0.0

    return {
        "config": s.masked_summary(),
        "account_mode": {
            "active_mode": account_mode_manager.active_mode,
            "accepting_new_orders": account_mode_manager.accepting_new_orders,
            "emergency_shutdown": account_mode_manager.emergency_shutdown,
            "live_owner_authorized": account_mode_manager.live_owner_authorized,
            "last_switch_report": account_mode_manager.last_switch_report,
        },
        "metrics": {
            "open_positions_count": len(open_positions),
            "closed_trades_count": len(closed_trades),
            "total_pnl": total_pnl,
            "win_rate_pct": win_rate,
        },
        "risk_state": {
            "trading_suspended": risk_engine.trading_suspended,
            "suspension_reason": risk_engine.suspension_reason,
            "recovery_conditions": risk_engine.recovery_conditions,
        },
        "telemetry": telemetry_hub.get_snapshot(),
    }


@router.get("/api/markets")
async def get_markets() -> Dict[str, Any]:
    return market_data_service.get_scanner_summary()


@router.post("/api/markets/scan")
async def trigger_market_scan(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    await market_data_service.scan_all_markets()
    return market_data_service.get_scanner_summary()


@router.get("/api/agents")
async def get_agents() -> Dict[str, Any]:
    return {
        "agents": ai_router.get_agent_availability(),
        "costs": ai_router.get_cost_summary(),
        "recent_logs": get_store().get_ai_logs(limit=30),
    }


@router.get("/api/decisions")
async def get_decisions() -> Dict[str, Any]:
    return {"decisions": get_store().get_decisions(limit=50)}


@router.post("/api/decisions/evaluate/{symbol}")
async def evaluate_symbol(symbol: str, _admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    return await decision_engine.evaluate_symbol(symbol.upper())


@router.post("/api/decisions/{decision_id}/approve")
async def approve_decision(decision_id: str, _admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    res = await decision_engine.approve_pending_decision(decision_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Approval failed"))
    return res


@router.post("/api/decisions/{decision_id}/reject")
async def reject_decision(
    decision_id: str,
    body: RejectRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
) -> Dict[str, Any]:
    res = await decision_engine.reject_pending_decision(decision_id, body.reason)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Rejection failed"))
    return res


@router.get("/api/risk")
async def get_risk_audits() -> Dict[str, Any]:
    return {
        "trading_suspended": risk_engine.trading_suspended,
        "suspension_reason": risk_engine.suspension_reason,
        "recovery_conditions": risk_engine.recovery_conditions,
        "audits": get_store().get_risk_audits(limit=50),
    }


@router.get("/api/positions")
async def get_positions() -> Dict[str, Any]:
    return {"positions": get_store().get_trades(status_filter="open", limit=100)}


@router.get("/api/history")
async def get_history() -> Dict[str, Any]:
    return {"trades": get_store().get_trades(limit=100)}


@router.get("/api/video")
async def get_video_status() -> Dict[str, Any]:
    return video_engine.get_status()


@router.get("/api/video/frame")
async def get_video_frame() -> Response:
    if not video_engine.last_frame_jpeg:
        raise HTTPException(status_code=404, detail="No live video frame available")
    return Response(content=video_engine.last_frame_jpeg, media_type="image/jpeg")


@router.post("/api/video/refresh")
async def refresh_video(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    await video_engine.process_once()
    return video_engine.get_status()


@router.post("/api/admin/authorize-live")
async def authorize_live_trading(
    body: LiveAuthRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
) -> Dict[str, Any]:
    if not body.confirm_live:
        raise HTTPException(status_code=400, detail="confirm_live must be true")
    reload_settings()
    report = await account_mode_manager.initialize_from_env(owner_authorized_live=True)
    await telegram_service.send_alert(f"OWNER LIVE AUTHORIZATION: mode={report.get('mode')} ok={report.get('ok')}")
    return report


@router.post("/api/admin/reload-env")
async def reload_env_and_switch(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    reload_settings()
    report = await account_mode_manager.initialize_from_env(owner_authorized_live=account_mode_manager.live_owner_authorized)
    await telegram_service.send_alert(f"ENV RELOADED: mode={report.get('mode')} ok={report.get('ok')}")
    return report


@router.post("/api/admin/emergency-shutdown")
async def emergency_shutdown(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    res = account_mode_manager.trigger_emergency_shutdown("Triggered from SLG Command Center")
    await telemetry_hub.update_stage("trading_execution", "halted", "Emergency shutdown active")
    await telegram_service.send_alert("EMERGENCY SHUTDOWN ACTIVATED FROM COMMAND CENTER")
    return res


@router.post("/api/admin/resume")
async def resume_system(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    res = account_mode_manager.resume_from_shutdown()
    await telemetry_hub.update_stage("trading_execution", "ready", "System resumed by admin")
    await telegram_service.send_alert("SLG SYSTEM RESUMED BY ADMIN")
    return res


@router.post("/api/admin/manage-positions")
async def run_position_management(_admin: Dict[str, Any] = Depends(get_current_admin)) -> Dict[str, Any]:
    actions = await trade_manager.manage_open_positions()
    return {"actions": actions}


@router.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket) -> None:
    await telemetry_hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await telemetry_hub.disconnect(websocket)
    except Exception:
        await telemetry_hub.disconnect(websocket)
