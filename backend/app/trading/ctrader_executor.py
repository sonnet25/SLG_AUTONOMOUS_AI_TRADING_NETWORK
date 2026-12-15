"""cTrader Open API trading execution and position management client."""

from __future__ import annotations

from typing import Any, Dict, Optional
import httpx

from app.config.settings import get_settings


class CTraderExecutor:
    """Handles cTrader Demo and Live account info, order execution, SL/TP updates, and closing."""

    DEMO_REST_BASE = "https://demo.ctraderapi.com"
    LIVE_REST_BASE = "https://live.ctraderapi.com"

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def _base_url(self) -> str:
        return self.LIVE_REST_BASE if get_settings().CTRADER_ENVIRONMENT == "live" else self.DEMO_REST_BASE

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {get_settings().CTRADER_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }

    async def get_account_info(self) -> Dict[str, Any]:
        s = get_settings()
        if not (s.CTRADER_ACCESS_TOKEN and s.CTRADER_ACCOUNT_ID):
            return {"available": False, "broker": "ctrader", "environment": s.CTRADER_ENVIRONMENT, "error": "Credentials missing"}
        url = f"{self._base_url()}/v2/accounts/{s.CTRADER_ACCOUNT_ID}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.get(url, headers=self._headers())
            if r.status_code != 200:
                return {"available": False, "broker": "ctrader", "environment": s.CTRADER_ENVIRONMENT, "error": f"HTTP {r.status_code}"}
            data = r.json()
            is_live_acct = bool(data.get("isLive", False))
            if s.CTRADER_ENVIRONMENT == "demo" and is_live_acct:
                return {"available": False, "broker": "ctrader", "environment": "demo", "error": "Account identity mismatch: live account returned in demo mode"}
            if s.CTRADER_ENVIRONMENT == "live" and not is_live_acct:
                return {"available": False, "broker": "ctrader", "environment": "live", "error": "Account identity mismatch: demo account returned in live mode"}
            return {
                "available": True,
                "broker": "ctrader",
                "environment": s.CTRADER_ENVIRONMENT,
                "account_id": s.CTRADER_ACCOUNT_ID,
                "is_live": is_live_acct,
                "trading_permitted": True,
                "equity": float(data.get("equity", data.get("balance", 0.0)) or 0.0),
                "available_margin": float(data.get("freeMargin", data.get("balance", 0.0)) or 0.0),
            }
        except Exception as exc:
            return {"available": False, "broker": "ctrader", "environment": s.CTRADER_ENVIRONMENT, "error": str(exc)}

    async def place_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        stop_loss: float,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        s = get_settings()
        if not (s.CTRADER_ACCESS_TOKEN and s.CTRADER_ACCOUNT_ID):
            return {"executed": False, "error": "cTrader credentials not configured"}
        url = f"{self._base_url()}/v2/accounts/{s.CTRADER_ACCOUNT_ID}/orders"
        payload: Dict[str, Any] = {
            "symbolName": symbol,
            "tradeSide": side.upper(),
            "orderType": "MARKET",
            "volume": volume,
            "stopLoss": stop_loss,
        }
        if take_profit is not None:
            payload["takeProfit"] = take_profit
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(url, headers=self._headers(), json=payload)
            if r.status_code not in (200, 201):
                return {"executed": False, "error": f"cTrader order rejected HTTP {r.status_code}: {r.text[:200]}"}
            data = r.json()
            pos_id = str(data.get("positionId", data.get("orderId", "")))
            return {
                "executed": bool(pos_id),
                "broker": "ctrader",
                "environment": s.CTRADER_ENVIRONMENT,
                "order_id": pos_id,
                "fill_price": float(data.get("executionPrice", 0.0) or 0.0),
                "executed_qty": volume,
                "raw": data,
            }
        except Exception as exc:
            return {"executed": False, "error": str(exc)}

    async def modify_position_sl_tp(self, position_id: str, stop_loss: Optional[float], take_profit: Optional[float]) -> Dict[str, Any]:
        s = get_settings()
        if not (s.CTRADER_ACCESS_TOKEN and s.CTRADER_ACCOUNT_ID):
            return {"ok": False, "error": "cTrader credentials not configured"}
        url = f"{self._base_url()}/v2/accounts/{s.CTRADER_ACCOUNT_ID}/positions/{position_id}"
        payload = {}
        if stop_loss is not None:
            payload["stopLoss"] = stop_loss
        if take_profit is not None:
            payload["takeProfit"] = take_profit
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.patch(url, headers=self._headers(), json=payload)
            return {"ok": r.status_code in (200, 204), "status_code": r.status_code}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def close_position(self, position_id: str, volume: Optional[float] = None) -> Dict[str, Any]:
        s = get_settings()
        if not (s.CTRADER_ACCESS_TOKEN and s.CTRADER_ACCOUNT_ID):
            return {"ok": False, "error": "cTrader credentials not configured"}
        url = f"{self._base_url()}/v2/accounts/{s.CTRADER_ACCOUNT_ID}/positions/{position_id}/close"
        payload = {"volume": volume} if volume is not None else {}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(url, headers=self._headers(), json=payload)
            return {"ok": r.status_code in (200, 204), "status_code": r.status_code}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
