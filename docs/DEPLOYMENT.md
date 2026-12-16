# Deployment Guide (Termux -> GitHub -> Render -> Vercel)

1. Push complete repository from Termux to GitHub.
2. **Render (Backend)**:
   - Create a PostgreSQL database in Render (Always-On starter or standard recommended for persistent trading).
   - Create a Web Service connected to the GitHub repo, using `backend/render.yaml` or Root Directory `backend`, Build Command `pip install -r requirements.txt`, Start Command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
   - Set all environment variables from `.env.example` (including `DATABASE_URL` from Render Postgres).
   - Use an always-on Render instance plan so background market loops and position management never sleep.
3. **Vercel (Dashboard)**:
   - Import the GitHub repo in Vercel with Root Directory `dashboard`, Framework `Vite`, Build Command `npm run build`, Output Directory `dist`.
   - Set `VITE_BACKEND_URL` to your Render backend URL (e.g. `https://slg-trading-backend.onrender.com`).
   - Update `FRONTEND_URL` on Render to your Vercel URL so CORS permits dashboard requests.
