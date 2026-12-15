"""Binance Testnet and Production trading execution client (withdrawals never enabled)."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Dict, List
from urllib.parse import urlencode
import httpx

from app.config.settings import get_settings


class BinanceExecutor:
    """Executes and verifies spot/margin orders on Binance Testnet or Production."""

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout

    def _sign(self, params: Dict[str, Any], secret: str) -> str:
        query = urlencode(params)
        return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()

    async def get_account_info(self) -> Dict[str, Any]:
        s = get_settings()
        if not (s.BINANCE_API_KEY and s.BINANCE_API_SECRET):
            return {"available": False, "broker": "binance", "environment": s.BINANCE_ENVIRONMENT, "error": "Credentials missing"}
        base = s.effective_binance_base_url
        params = {"timestamp": int(time.time() * 1000)}
        params["signature"] = self._sign(params, s.BINANCE_API_SECRET)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.get(
                    f"{base}/api/v3/account",
                    params=params,
                    headers={"X-MBX-APIKEY": s.BINANCE_API_KEY},
                )
            if r.status_code != 200:
                return {"available": False, "broker": "binance", "environment": s.BINANCE_ENVIRONMENT, "error": f"HTTP {r.status_code}"}
            data = r.json()
            usdt_free = 0.0
            for bal in data.get("balances", []):
                if bal.get("asset") == "USDT":
                    usdt_free = float(bal.get("free", 0.0) or 0.0)
                    break
            return {
                "available": True,
                "broker": "binance",
                "environment": s.BINANCE_ENVIRONMENT,
                "account_type": data.get("accountType", "SPOT"),
                "trading_permitted": bool(data.get("canTrade", False)),
                "withdraw_enabled": False,  # Never enable withdrawals
                "available_margin": usdt_free,
                "equity": usdt_free,
            }
        except Exception as exc:
            return {"available": False, "broker": "binance", "environment": s.BINANCE_ENVIRONMENT, "error": str(exc)}

    async def place_order(self, symbol: str, side: str, quantity: float) -> Dict[str, Any]:
        s = get_settings()
        if not (s.BINANCE_API_KEY and s.BINANCE_API_SECRET):
            return {"executed": False, "error": "Binance credentials not configured"}
        base = s.effective_binance_base_url
        params = {
            "symbol": symbol,
            "side": side.upper(),
            "type": "MARKET",
            "quantity": f"{quantity:.6f}".rstrip("0").rstrip("."),
            "timestamp": int(time.time() * 1000),
        }
        params["signature"] = self._sign(params, s.BINANCE_API_SECRET)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{base}/api/v3/order",
                    params=params,
                    headers={"X-MBX-APIKEY": s.BINANCE_API_KEY},
                )
            if r.status_code != 200:
                return {"executed": False, "error": f"Binance order rejected HTTP {r.status_code}: {r.text[:200]}"}
            data = r.json()
            order_id = str(data.get("orderId", ""))
            verified = await self.verify_order(symbol, order_id) if order_id else False
            fills = data.get("fills", [])
            avg_price = float(fills[0]["price"]) if fills else float(data.get("price", 0.0) or 0.0)
            return {
                "executed": verified,
                "broker": "binance",
                "environment": s.BINANCE_ENVIRONMENT,
                "order_id": order_id,
                "status": data.get("status", "UNKNOWN"),
                "fill_price": avg_price,
                "executed_qty": float(data.get("executedQty", quantity) or quantity),
                "raw": data,
            }
        except Exception as exc:
            return {"executed": False, "error": str(exc)}

    async def verify_order(self, symbol: str, order_id: str) -> bool:
        s = get_settings()
        base = s.effective_binance_base_url
        params = {"symbol": symbol, "orderId": order_id, "timestamp": int(time.time() * 1000)}
        params["signature"] = self._sign(params, s.BINANCE_API_SECRET)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.get(
                    f"{base}/api/v3/order",
                    params=params,
                    headers={"X-MBX-APIKEY": s.BINANCE_API_KEY},
                )
            if r.status_code != 200:
                return False
            status = r.json().get("status", "")
            return status in {"FILLED", "PARTIALLY_FILLED", "NEW"}
        except Exception:
            return False
