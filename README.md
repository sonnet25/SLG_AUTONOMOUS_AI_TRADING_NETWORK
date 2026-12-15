# SLG AUTONOMOUS AI TRADING NETWORK

Complete Multi-Agent AI Trading, Adaptive Risk Management, Live Video Automation & Cloud Deployment Ecosystem (`SLG AI COMMAND CENTER`).

## Core Capabilities
- **5-Agent AI Intelligence Network**:
  - `AGENT 01`: GPT Central Decision AI
  - `AGENT 02`: Claude Market Structure AI (SMC/ICT, BOS, CHoCH, FVG, Order Blocks)
  - `AGENT 03`: Gemini Fundamental AI (Macro, Fed, USD/DXY, Gold, Oil/OPEC, News)
  - `AGENT 04`: Groq Fast Analysis AI (Rapid screening & market regime classification)
  - `AGENT 05`: DeepSeek Verification AI (Contradiction & weak-setup detection)
- **Market Data Network**: Real-time Binance (Crypto), cTrader Open API (Forex, XAUUSD, USOIL), and NewsAPI with data quality/freshness verification.
- **Autonomous AI Risk Management + Deterministic Safety Layer**: Adaptive AI sizing and exposure control backed by an un-bypassable deterministic safety validator (mandatory SL, margin/bounds checks, anti-Martingale).
- **Environment-Controlled Demo/Real Switching**: Switch between Demo/Testnet and Live/Production via Render environment variables without editing source code, gated by authenticated owner authorization.
- **Live Video Automation Engine**: Independent FFmpeg/OpenCV HLS/RTSP processor with live dashboard preview, optional Gemini Vision analysis, and Telegram disconnection alerts.
- **Telegram Automation**: Real-time trade/risk/video alerts and authenticated owner commands (`/approve`, `/reject`, `/shutdown`, `/resume`, `/status`, `/report`).

## Quick Start (Android Termux)
```bash
bash scripts/setup.sh
bash scripts/validate_env.sh
bash scripts/test_system.sh
cd backend && source .venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

See `docs/ARCHITECTURE.md`, `docs/API_SETUP.md`, `docs/ENV_CONFIGURATION.md`, `docs/DEPLOYMENT.md`, and `docs/USER_GUIDE.md` for full details.
