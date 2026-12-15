# API Setup Guide

## 1. AI Providers
- **OpenAI**: Create an API key at `platform.openai.com` -> set `OPENAI_API_KEY` and `OPENAI_MODEL=gpt-4o`.
- **Anthropic Claude**: Create an API key at `console.anthropic.com` -> set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL=claude-3-5-sonnet-20241022`.
- **Google Gemini**: Create an API key at `aistudio.google.com` -> set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-2.0-flash`.
- **Groq**: Create an API key at `console.groq.com` -> set `GROQ_API_KEY` and `GROQ_MODEL=llama-3.3-70b-versatile`.
- **DeepSeek**: Create an API key at `platform.deepseek.com` -> set `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL=deepseek-chat`.

## 2. Financial Brokers & Market Data
- **Binance**:
  - Demo/Testnet: Generate Testnet keys at `testnet.binance.vision`, set `BINANCE_ENVIRONMENT=testnet` and `BINANCE_BASE_URL=https://testnet.binance.vision`.
  - Production: Generate Spot/Margin API keys at `binance.com` with **Withdrawals DISABLED**, set `BINANCE_ENVIRONMENT=production` and `BINANCE_BASE_URL=https://api.binance.com`.
- **cTrader Open API**:
  - Register an app at `openapi.ctrader.com` to obtain `CTRADER_CLIENT_ID`, `CTRADER_CLIENT_SECRET`, `CTRADER_ACCESS_TOKEN`, `CTRADER_REFRESH_TOKEN`, and `CTRADER_ACCOUNT_ID`.
  - Set `CTRADER_ENVIRONMENT=demo` for Demo accounts or `CTRADER_ENVIRONMENT=live` for Live accounts.
- **NewsAPI**: Register at `newsapi.org` -> set `NEWSAPI_API_KEY`.

## 3. Telegram Bot
1. Message `@BotFather` on Telegram and run `/newbot` to get `TELEGRAM_BOT_TOKEN`.
2. Send a message to your bot, then query `https://api.telegram.org/bot<TOKEN>/getUpdates` to find your numeric `TELEGRAM_CHAT_ID`.
3. Set `TELEGRAM_ENABLED=true`.
