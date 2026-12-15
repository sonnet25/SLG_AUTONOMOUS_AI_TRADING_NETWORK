# Environment Configuration & Demo/Real Account Switching

## Demo Configuration (Safe Testing)
Set these exact variables in `.env` (local) or Render Environment Variables (cloud):
```env
TRADING_MODE=demo
CTRADER_ENVIRONMENT=demo
BINANCE_ENVIRONMENT=testnet
AUTO_TRADING_ENABLED=false
REQUIRE_TRADE_APPROVAL=true
LIVE_TRADING_ENABLED=false
```

## Real Trading Configuration (Production)
Switch to Real Trading **without editing any source code** by updating Render Environment Variables:
```env
TRADING_MODE=live
CTRADER_ENVIRONMENT=live
BINANCE_ENVIRONMENT=production
AUTO_TRADING_ENABLED=true
REQUIRE_TRADE_APPROVAL=false
LIVE_TRADING_ENABLED=true
```
**Mandatory Owner Authorization:** After Render restarts with `TRADING_MODE=live`, log in to the **SLG AI Command Center** as Admin and click **Authorize Live Mode** (calls `POST /api/admin/authorize-live`). Without explicit authenticated owner authorization, the system remains halted and will not submit live orders.

## Live Video Configuration
```env
LIVE_VIDEO_ENABLED=true
LIVE_VIDEO_SOURCE_URL=https://your-stream-host/live/feed.m3u8
LIVE_VIDEO_SOURCE_TYPE=hls
LIVE_VIDEO_TITLE=SLG LIVE MARKET FEED
LIVE_VIDEO_AUTO_RECONNECT=true
LIVE_VIDEO_AI_ANALYSIS_ENABLED=true
LIVE_VIDEO_FRAME_INTERVAL_SECONDS=5
LIVE_VIDEO_MAX_PROCESSING_FPS=1
VIDEO_STORAGE_PATH=/tmp/slg-video
VIDEO_RECORDING_ENABLED=false
VIDEO_RECORDING_RETENTION_HOURS=24
```
Note: `LIVE_VIDEO_SOURCE_URL` must be a direct compatible stream (`.m3u8` HLS, `rtsp://`, or direct HTTP media stream), not a browser watch page URL.
