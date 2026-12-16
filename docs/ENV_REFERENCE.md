# Environment Variable Reference

Configure all backend variables in `backend/.env` (locally) or Render Dashboard (production). Never place backend secrets in `dashboard/`.

| Variable | Purpose | Location |
|---|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI GPT Central Intelligence credentials & model ID | Backend `.env` / Render |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Anthropic Claude SMC/ICT analyst credentials & model ID | Backend `.env` / Render |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Google Gemini macro/fundamental analyst credentials & model ID | Backend `.env` / Render |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq rapid scanner credentials & model ID | Backend `.env` / Render |
| `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` | DeepSeek independent validator credentials & model ID | Backend `.env` / Render |
| `BINANCE_API_KEY`, `BINANCE_API_SECRET`, `BINANCE_BASE_URL` | Binance REST/WebSocket market data & connectivity | Backend `.env` / Render |
| `NEWSAPI_API_KEY`, `FINNHUB_API_KEY`, `TWELVEDATA_API_KEY` | Financial news, economic calendar, and cross-asset OHLCV feeds | Backend `.env` / Render |
| `CTRADER_CLIENT_ID`, `CTRADER_CLIENT_SECRET`, `CTRADER_ACCESS_TOKEN`, `CTRADER_REFRESH_TOKEN`, `CTRADER_ACCOUNT_ID`, `CTRADER_REDIRECT_URI`, `CTRADER_ENVIRONMENT` | cTrader Open API OAuth + account credentials (`demo` or `live`) | Backend `.env` / Render |
| `DATABASE_URL` | SQLAlchemy async DB URI (`sqlite+aiosqlite:///...` or Render Postgres `postgresql://...`) | Backend `.env` / Render |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram execution and emergency alert notifications | Backend `.env` / Render |
| `APP_ENV`, `APP_SECRET_KEY`, `BACKEND_URL`, `FRONTEND_URL`, `LOG_LEVEL` | App environment, JWT signing key, CORS origins, logging verbosity | Backend `.env` / Render |
| `TRADING_ENABLED`, `INTRADAY_ONLY`, `TRADING_TIMEZONE`, `DAILY_CUTOFF_TIME` | Master trading toggle, intraday enforcement, timezone, flat cutoff (`HH:MM`) | Backend `.env` / Render |
| `VIDEO_ENABLED`, `VIDEO_TITLE`, `VIDEO_SOURCE_URL`, `VIDEO_EMBED_URL`, `VIDEO_DESCRIPTION`, `VIDEO_CATEGORY`, `VIDEO_LIVE_STATUS` | Initial default live-stream configuration | Backend `.env` / Render |
| `DASHBOARD_ADMIN_USERNAME`, `DASHBOARD_ADMIN_PASSWORD_HASH` | Admin authentication for SLG AI Command Center | Backend `.env` / Render |
| `VITE_BACKEND_URL` | Public URL of the Render backend service | Vercel Env Vars |
