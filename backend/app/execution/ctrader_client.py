import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import websockets

from app.config.settings import get_settings
from app.monitoring.health_monitor import health_monitor

logger = logging.getLogger("slg.ctrader")

# Verified Spotware cTrader Open API Payload Types
PT_ERROR_RES = 50
PT_HEARTBEAT_EVENT = 51
PT_APP_AUTH_REQ = 2100
PT_APP_AUTH_RES = 2101
PT_ACC_AUTH_REQ = 2102
PT_ACC_AUTH_RES = 2103
PT_NEW_ORDER_REQ = 2106
PT_CANCEL_ORDER_REQ = 2108
PT_AMEND_SLTP_REQ = 2110
PT_CLOSE_POS_REQ = 2111
PT_SYMBOLS_LIST_REQ = 2114
PT_SYMBOLS_LIST_RES = 2115
PT_SYMBOL_BY_ID_REQ = 2116
PT_SYMBOL_BY_ID_RES = 2117
PT_TRADER_REQ = 2121
PT_TRADER_RES = 2122
PT_RECONCILE_REQ = 2124
PT_RECONCILE_RES = 2125
PT_EXECUTION_EVENT = 2126
PT_SUBSCRIBE_SPOTS_REQ = 2127
PT_SUBSCRIBE_SPOTS_RES = 2128
PT_SPOT_EVENT = 2131
PT_ORDER_ERROR_EVENT = 2132
PT_GET_TRENDBARS_REQ = 2137
PT_GET_TRENDBARS_RES = 2138
PT_OA_ERROR_RES = 2142

TRENDBAR_PERIOD = {"M5": 5, "M15": 7, "H1": 9, "H4": 10, "D1": 12}


class CTraderOpenAPIClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.ws: Any = None
        self.connected: bool = False
        self.authenticated: bool = False
        self._pending: dict[str, asyncio.Future] = {}
        self._reader_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._stop: bool = False
        self.symbols_by_name: dict[str, dict[str, Any]] = {}
        self.symbols_by_id: dict[int, dict[str, Any]] = {}
        self.live_ticks: dict[str, dict[str, Any]] = {}
        self.account_info: dict[str, Any] = {}
        self.access_token: str = self.settings.CTRADER_ACCESS_TOKEN
        self.refresh_token: str = self.settings.CTRADER_REFRESH_TOKEN

    @property
    def ws_endpoint(self) -> str:
        if self.settings.CTRADER_ENVIRONMENT == "live":
            return "wss://live.ctraderapi.com:5036"
        return "wss://demo.ctraderapi.com:5036"

    @property
    def configured(self) -> bool:
        return bool(
            self.settings.CTRADER_CLIENT_ID
            and self.settings.CTRADER_CLIENT_SECRET
            and self.access_token
            and self.settings.CTRADER_ACCOUNT_ID
        )

    async def refresh_oauth_token(self) -> bool:
        if not (self.refresh_token and self.settings.CTRADER_CLIENT_ID and self.settings.CTRADER_CLIENT_SECRET):
            return False
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://openapi.ctrader.com/apps/token",
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": self.refresh_token,
                        "client_id": self.settings.CTRADER_CLIENT_ID,
                        "client_secret": self.settings.CTRADER_CLIENT_SECRET,
                    },
                )
                if r.status_code != 200:
                    return False
                d = r.json()
                if d.get("accessToken"):
                    self.access_token = d["accessToken"]
                    if d.get("refreshToken"):
                        self.refresh_token = d["refreshToken"]
                    return True
                return False
        except Exception as exc:
            logger.warning("cTrader token refresh failed: %s", exc)
            return False

    async def connect(self) -> bool:
        if not self.configured:
            health_monitor.update_status("ctrader", "UNCONFIGURED", "Missing cTrader credentials")
            return False
        self._stop = False
        try:
            self.ws = await websockets.connect(self.ws_endpoint, ping_interval=None, max_size=4 * 1024 * 1024)
            self.connected = True
            self._reader_task = asyncio.create_task(self._read_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

            await self._request(
                PT_APP_AUTH_REQ,
                {
                    "clientId": self.settings.CTRADER_CLIENT_ID,
                    "clientSecret": self.settings.CTRADER_CLIENT_SECRET,
                },
            )
            try:
                await self._request(
                    PT_ACC_AUTH_REQ,
                    {
                        "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
                        "accessToken": self.access_token,
                    },
                )
            except RuntimeError as auth_err:
                if "TOKEN" in str(auth_err).upper() and await self.refresh_oauth_token():
                    await self._request(
                        PT_ACC_AUTH_REQ,
                        {
                            "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
                            "accessToken": self.access_token,
                        },
                    )
                else:
                    raise

            self.authenticated = True
            await self.discover_symbols()
            await self.refresh_account_info()
            health_monitor.update_status(
                "ctrader",
                "ONLINE",
                f"Connected ({self.settings.CTRADER_ENVIRONMENT.upper()}) Account {self.settings.CTRADER_ACCOUNT_ID}",
            )
            return True
        except Exception as exc:
            self.connected = False
            self.authenticated = False
            health_monitor.update_status("ctrader", "OFFLINE", str(exc))
            logger.warning("cTrader connection failed: %s", exc)
            return False

    async def disconnect(self) -> None:
        self._stop = True
        self.connected = False
        self.authenticated = False
        for t in (self._reader_task, self._heartbeat_task):
            if t:
                t.cancel()
        if self.ws:
            await self.ws.close()

    async def _send(self, payload_type: int, payload: dict[str, Any], client_msg_id: str | None = None) -> str:
        if not self.ws or not self.connected:
            raise RuntimeError("cTrader WebSocket is not connected")
        cid = client_msg_id or uuid.uuid4().hex
        frame = {"clientMsgId": cid, "payloadType": payload_type, "payload": payload}
        await self.ws.send(json.dumps(frame))
        return cid

    async def _request(self, payload_type: int, payload: dict[str, Any], timeout: float = 15.0) -> dict[str, Any]:
        cid = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[cid] = fut
        try:
            await self._send(payload_type, payload, cid)
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(cid, None)

    async def _heartbeat_loop(self) -> None:
        while not self._stop and self.connected:
            try:
                await asyncio.sleep(20)
                await self._send(PT_HEARTBEAT_EVENT, {})
            except asyncio.CancelledError:
                break
            except Exception:
                break

    async def _read_loop(self) -> None:
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                pt = msg.get("payloadType")
                cid = msg.get("clientMsgId")
                payload = msg.get("payload", {})

                if pt in (PT_ERROR_RES, PT_OA_ERROR_RES):
                    err = payload.get("description") or payload.get("errorCode") or "cTrader Error"
                    if cid and cid in self._pending and not self._pending[cid].done():
                        self._pending[cid].set_exception(RuntimeError(str(err)))
                    continue

                if pt == PT_SPOT_EVENT:
                    self._handle_spot_event(payload)

                if cid and cid in self._pending and not self._pending[cid].done():
                    self._pending[cid].set_result(msg)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.connected = False
            self.authenticated = False
            health_monitor.update_status("ctrader", "RECONNECTING", str(exc))

    def _handle_spot_event(self, payload: dict[str, Any]) -> None:
        sym_id = payload.get("symbolId")
        sym = self.symbols_by_id.get(sym_id)
        if not sym:
            return
        name = sym["symbolName"]
        prev = self.live_ticks.get(name, {})
        bid = payload["bid"] / 100000.0 if "bid" in payload else prev.get("bid")
        ask = payload["ask"] / 100000.0 if "ask" in payload else prev.get("ask")
        if bid and ask:
            self.live_ticks[name] = {
                "symbol": name,
                "bid": bid,
                "ask": ask,
                "mid": (bid + ask) / 2.0,
                "spread": max(0.0, ask - bid),
                "timestamp_ms": int(datetime.now(timezone.utc).timestamp() * 1000),
                "source": "ctrader",
            }

    async def discover_symbols(self) -> None:
        res = await self._request(
            PT_SYMBOLS_LIST_REQ,
            {"ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID)},
        )
        symbols = res.get("payload", {}).get("symbol", [])
        wanted = {"EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "USOIL", "WTI", "BTCUSD", "ETHUSD"}
        target_ids = []
        for s in symbols:
            name = s.get("symbolName", "").upper()
            self.symbols_by_name[name] = s
            self.symbols_by_id[int(s["symbolId"])] = s
            if name in wanted:
                target_ids.append(int(s["symbolId"]))
        if target_ids:
            detail_res = await self._request(
                PT_SYMBOL_BY_ID_REQ,
                {"ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID), "symbolId": target_ids},
            )
            for full_sym in detail_res.get("payload", {}).get("symbol", []):
                name = full_sym.get("symbolName", "").upper()
                self.symbols_by_name[name] = full_sym
                self.symbols_by_id[int(full_sym["symbolId"])] = full_sym
            await self._request(
                PT_SUBSCRIBE_SPOTS_REQ,
                {"ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID), "symbolId": target_ids},
            )

    def get_instrument_spec(self, instrument: str) -> dict[str, Any]:
        sym = self.symbols_by_name.get(instrument.upper())
        if not sym:
            return {
                "instrument": instrument.upper(),
                "broker_symbol_found": False,
                "lot_size_units": 100000,
                "min_volume_lots": 0.01,
                "max_volume_lots": 50.0,
                "step_volume_lots": 0.01,
                "digits": 5,
            }
        lot_units = int(sym.get("lotSize") or 10000000) / 100.0
        min_vol_units = int(sym.get("minVolume") or 100000) / 100.0
        max_vol_units = int(sym.get("maxVolume") or 1000000000) / 100.0
        step_vol_units = int(sym.get("stepVolume") or 100000) / 100.0
        return {
            "instrument": instrument.upper(),
            "broker_symbol_found": True,
            "symbol_id": int(sym["symbolId"]),
            "lot_size_units": lot_units,
            "min_volume_lots": round(min_vol_units / lot_units, 4),
            "max_volume_lots": round(max_vol_units / lot_units, 4),
            "step_volume_lots": round(step_vol_units / lot_units, 4),
            "digits": int(sym.get("digits") or 5),
        }

    def lots_to_ctrader_volume(self, instrument: str, lots: float) -> int:
        spec = self.get_instrument_spec(instrument)
        clamped = max(spec["min_volume_lots"], min(spec["max_volume_lots"], lots))
        step = max(spec["step_volume_lots"], 0.001)
        rounded_lots = round(round(clamped / step) * step, 4)
        return int(round(rounded_lots * spec["lot_size_units"] * 100))

    async def refresh_account_info(self) -> dict[str, Any]:
        if not self.authenticated:
            return self.account_info
        res = await self._request(
            PT_TRADER_REQ,
            {"ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID)},
        )
        trader = res.get("payload", {}).get("trader", {})
        digits = int(trader.get("moneyDigits", 2))
        divisor = float(10 ** digits)
        balance = float(trader.get("balance", 0)) / divisor
        self.account_info = {
            "account_id": self.settings.CTRADER_ACCOUNT_ID,
            "environment": self.settings.CTRADER_ENVIRONMENT,
            "balance": balance,
            "equity": balance,
            "free_margin": balance,
            "leverage_in_cents": trader.get("leverageInCents", 0),
            "currency_digits": digits,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        return self.account_info

    async def reconcile(self) -> dict[str, Any]:
        if not self.authenticated:
            return {"positions": [], "orders": []}
        res = await self._request(
            PT_RECONCILE_REQ,
            {"ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID)},
        )
        p = res.get("payload", {})
        positions = []
        for pos in p.get("position", []):
            td = pos.get("tradeData", {})
            sym_id = int(td.get("symbolId", 0))
            sym = self.symbols_by_id.get(sym_id, {})
            name = sym.get("symbolName", str(sym_id))
            spec = self.get_instrument_spec(name)
            vol_lots = (int(td.get("volume", 0)) / 100.0) / max(spec["lot_size_units"], 1)
            positions.append(
                {
                    "broker_position_id": str(pos.get("positionId")),
                    "instrument": name,
                    "direction": "BUY" if td.get("tradeSide") == 1 else "SELL",
                    "volume_lots": round(vol_lots, 4),
                    "entry_price": float(pos.get("price", 0.0)),
                    "stop_loss": float(pos["stopLoss"]) if pos.get("stopLoss") else None,
                    "take_profit": float(pos["takeProfit"]) if pos.get("takeProfit") else None,
                }
            )
        return {"positions": positions, "orders": p.get("order", [])}

    async def get_trendbars(self, instrument: str, timeframe: str, count: int = 100) -> list[dict[str, Any]]:
        if not self.authenticated:
            return []
        sym = self.symbols_by_name.get(instrument.upper())
        if not sym:
            return []
        period = TRENDBAR_PERIOD.get(timeframe, 7)
        to_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
        from_ts = int((datetime.now(timezone.utc) - timedelta(days=14 if timeframe == "D1" else 5)).timestamp() * 1000)
        res = await self._request(
            PT_GET_TRENDBARS_REQ,
            {
                "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
                "symbolId": int(sym["symbolId"]),
                "period": period,
                "fromTimestamp": from_ts,
                "toTimestamp": to_ts,
                "count": count,
            },
        )
        bars = []
        for b in res.get("payload", {}).get("trendbar", []):
            low = float(b.get("low", 0)) / 100000.0
            open_p = low + float(b.get("deltaOpen", 0)) / 100000.0
            high_p = low + float(b.get("deltaHigh", 0)) / 100000.0
            close_p = low + float(b.get("deltaClose", 0)) / 100000.0
            ts_ms = int(b.get("utcTimestampInMinutes", 0)) * 60 * 1000
            bars.append(
                {
                    "timestamp_ms": ts_ms,
                    "timestamp_iso": datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat(),
                    "open": open_p,
                    "high": high_p,
                    "low": low,
                    "close": close_p,
                    "volume": float(b.get("volume", 0)),
                    "source": "ctrader",
                }
            )
        return bars

    async def place_market_order(
        self,
        instrument: str,
        direction: str,
        volume_lots: float,
        stop_loss: float | None,
        take_profit: float | None,
        label: str = "SLG_AI",
    ) -> dict[str, Any]:
        if not self.authenticated:
            raise RuntimeError("cTrader is not authenticated")
        sym = self.symbols_by_name.get(instrument.upper())
        if not sym:
            raise RuntimeError(f"Instrument {instrument} not found on cTrader broker account")
        volume = self.lots_to_ctrader_volume(instrument, volume_lots)
        trade_side = 1 if direction.upper() == "BUY" else 2
        payload: dict[str, Any] = {
            "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
            "symbolId": int(sym["symbolId"]),
            "orderType": 1,
            "tradeSide": trade_side,
            "volume": volume,
            "label": label,
        }
        if stop_loss:
            payload["stopLoss"] = float(stop_loss)
        if take_profit:
            payload["takeProfit"] = float(take_profit)
        return await self._request(PT_NEW_ORDER_REQ, payload, timeout=20.0)

    async def amend_position_sltp(
        self, position_id: int, stop_loss: float | None, take_profit: float | None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
            "positionId": int(position_id),
        }
        if stop_loss is not None:
            payload["stopLoss"] = float(stop_loss)
        if take_profit is not None:
            payload["takeProfit"] = float(take_profit)
        return await self._request(PT_AMEND_SLTP_REQ, payload)

    async def close_position(self, position_id: int, instrument: str, volume_lots: float) -> dict[str, Any]:
        volume = self.lots_to_ctrader_volume(instrument, volume_lots)
        return await self._request(
            PT_CLOSE_POS_REQ,
            {
                "ctidTraderAccountId": int(self.settings.CTRADER_ACCOUNT_ID),
                "positionId": int(position_id),
                "volume": volume,
            },
        )
