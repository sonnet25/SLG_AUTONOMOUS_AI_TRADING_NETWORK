# SLG Autonomous AI Trading Network (v1.0)

Production-oriented, multi-agent autonomous intraday trading infrastructure supporting **Forex**, **Gold (XAUUSD)**, **Crude Oil (WTI / USOIL)**, and **Cryptocurrency**.

## Architecture
- **5 Specialized AI Analysts**: OpenAI GPT (Central Intelligence), Anthropic Claude (Institutional SMC/ICT Structure), Google Gemini (Macro & Fundamentals), Groq (Rapid Scanner), DeepSeek (Independent Devil's Advocate Validator).
- **Dynamic Orchestration**: Task routing by instrument, market regime, quota, latency, and provider health with caching, rate-limit protection, and fallback chains.
- **AI-Led Money & Risk Management**: No arbitrary static risk percentages; the AI analyst team evaluates margin, volatility, correlation, and placement while the execution layer enforces strict broker constraints and technical safeguards.
- **Intraday-Only Execution**: cTrader Open API (WebSocket JSON protocol, identical path for demo or live credentials) + real-time feeds from Binance, Twelve Data, Finnhub, and NewsAPI.
- **SLG AI Command Center**: Dark institutional UI with real-time WebSocket updates, live video automation controls, and emergency shutdown.

See `docs/ENV_REFERENCE.md` and `docs/DEPLOYMENT.md`.
