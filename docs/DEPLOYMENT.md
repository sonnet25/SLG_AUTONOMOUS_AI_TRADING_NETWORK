# Deployment Guide (Termux -> GitHub -> Render -> Vercel)

## 1. Push to GitHub from Termux
```bash
cd ~/SLG_AUTONOMOUS_AI_TRADING_NETWORK
git init -b main
git add .
git commit -m "Initial production release: SLG Autonomous AI Trading Network"
git remote add origin https://github.com/<YOUR_USERNAME>/SLG_AUTONOMOUS_AI_TRADING_NETWORK.git
git push -u origin main
```

## 2. Deploy Backend & Persistent Workers on Render
1. Open Render Dashboard -> **New +** -> **Blueprint**.
2. Connect your `SLG_AUTONOMOUS_AI_TRADING_NETWORK` GitHub repository.
3. Render reads `render.yaml` and provisions:
   - `slg-backend-api` (FastAPI + WebSocket)
   - `slg-trading-worker` (always-on trading & risk engine)
   - `slg-video-worker` (independent FFmpeg/OpenCV video automation)
   - `slg-telegram-worker` (Telegram bot poller)
   - `slg-postgres` & `slg-redis`
4. Add your private API keys and `ADMIN_PASSWORD_HASH` in Render Environment Groups/Variables.
5. Verify health at `https://<your-render-service>.onrender.com/health`.

## 3. Deploy Dashboard on Vercel
1. Open Vercel Dashboard -> **Add New Project** -> Import `SLG_AUTONOMOUS_AI_TRADING_NETWORK`.
2. Set **Root Directory** to `dashboard`.
3. Deploy (no build step required; `vercel.json` configures static headers).
4. Open your Vercel URL, enter your Render Backend URL in the **Backend API URL** field, and click **Connect**.
