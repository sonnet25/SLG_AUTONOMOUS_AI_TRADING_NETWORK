# SLG Autonomous AI Trading Network — System Architecture

## 1. High-Level Topology
- **Frontend (`dashboard/`, Vercel)**: Static institutional dark terminal (`SLG AI COMMAND CENTER`) connecting to the backend via HTTPS REST and WebSockets (`/ws/telemetry`). Never stores API secrets or executes persistent trading loops.
- **Backend API (`backend/app/main.py`, Render Web Service)**: FastAPI + AsyncIO server exposing REST endpoints, JWT admin authentication, and real-time WebSocket telemetry.
- **Persistent Workers (`backend/app/worker.py`, Render Paid Workers)**:
  - `trading`: Runs Market Data Network, Central AI Decision Engine, Autonomous AI Risk Management Engine, Trading Execution Router, and Intelligent Trade Management.
  - `video`: Runs `SLGLiveVideoEngine` independently using OpenCV/FFmpeg for HLS/RTSP/HTTP live streams and optional Gemini Vision frame analysis.
  - `telegram`: Polls Telegram Bot API for authenticated owner commands (`/status`, `/approve`, `/reject`, `/shutdown`, `/resume`, `/positions`, `/report`).
- **Persistence (`backend/app/database/`)**: PostgreSQL via SQLAlchemy 2.0 in production (`DATABASE_URL`), with automatic SQLite support for local Termux testing.

## 2. Five-Agent Intelligence Pipeline
1. **AGENT 04 — Groq Fast Analysis AI** (`groq` primary): Rapid market condition screening and escalation gating.
2. **AGENT 02 — Claude Market Structure AI** (`anthropic` primary): SMC/ICT structure (BOS, CHoCH, liquidity sweeps, FVGs, Order Blocks, S/R).
3. **AGENT 03 — Gemini Fundamental AI** (`gemini` primary): Macro news, Fed/rates, DXY, Gold, Crude Oil/OPEC, geopolitical events.
4. **AGENT 05 — DeepSeek Verification AI** (`deepseek` primary): Contradiction detection, weak setup identification, risk warnings.
5. **AGENT 01 — GPT Central Decision AI** (`openai` primary): Synthesizes all reports into `BUY`, `SELL`, or `NO_TRADE`.

## 3. Two-Layer Risk & Safety Architecture
- **SLG Autonomous AI Risk Management Engine (`risk_management/ai_risk_engine.py`)**: Dynamically evaluates equity, margin, drawdown, volatility, liquidity, spread, correlation, and news to size positions, reduce exposure, or suspend trading. No hardcoded daily limits or fixed numerical risk caps.
- **Deterministic Safety Layer (`risk_management/safety_layer.py`)**: Un-bypassable code-level guard enforcing mandatory directional Stop Loss, broker min/max bounds, margin availability, duplicate/anti-Martingale blocking, and emergency shutdown status.
