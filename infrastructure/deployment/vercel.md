# Launching on Vercel

## Fix: "exceeds 500 MB" and "only plain text on a white page"
- **Never upload the `frontend` folder itself** (drag-and-drop or CLI from a folder that has `node_modules` and `.next`). Those two folders are ~640 MB and are rebuilt by Vercel anyway. The source is under 1 MB. `frontend/.gitignore` and `frontend/.vercelignore` now exclude them. Upload the **zip** (it has neither), push to GitHub, or run `vercel` from a fresh clone.
- Import the **GitHub repo into Vercel** (vercel.com/new), set **Root Directory = `frontend`**. Do not use GitHub Pages: it only serves static files, so the stylesheet and scripts never load and the page shows as bare text on white.
- Tailwind, PostCSS and TypeScript are now normal `dependencies`, so the styles still build when a host skips dev dependencies.
- The map loads tiles from OpenStreetMap in the visitor's browser, so nothing extra is needed.

Vercel hosts the **Next.js frontend only**. The FastAPI API, Celery worker/scheduler, PostgreSQL and Redis need a host that runs long-lived processes (Render, Railway, Fly.io; Neon/Supabase for Postgres; Upstash for Redis). `render.yaml` in the repo root is a ready blueprint.

## 1. Deploy the backend first
1. Push the repo to GitHub. On Render: New → Blueprint → pick the repo (`render.yaml`). Fill the `sync: false` variables:
   `CREDENTIALS_KEY` (generate: `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`), `PUBLIC_URL` and `CORS_ORIGINS` (your final https domain).
2. Run the schema once: `psql $DATABASE_URL -f database/migrations/001_init.sql` (tables are also created on first start).
3. Add data/auth keys as env vars: `TRAVELPAYOUTS_TOKEN`, `TRAVELPAYOUTS_MARKER`, `AMADEUS_*`, `GOOGLE_*`, `MICROSOFT_*`, `X_*`, `WHATSAPP_*`.
4. The API refuses to start in production with default secrets or `PAYMENTS_MODE=simulated`. Until a real payment gateway adapter exists, keep real-supplier **redirect** only (users book on the seller's site) and use `PAYMENTS_MODE=disabled`.

## 2. Deploy the frontend on Vercel
1. Import the repo, **Root Directory = `frontend`**, framework Next.js.
2. Environment variable (set for Production *and* Preview, it is read at build time):
   `API_INTERNAL_URL = https://<your-api>.onrender.com`
3. Deploy, then add your custom domain. The site calls `/api/*` on its own origin and Vercel proxies it to the API, so no CORS or cookies are involved.

## Your values (domain: fair-fare.vercel.app)
- Backend env: `PUBLIC_URL=https://fair-fare.vercel.app` and `CORS_ORIGINS=https://fair-fare.vercel.app`
- Vercel project name: `fair-fare` (this is what gives you fair-fare.vercel.app; if the name is taken Vercel will add a suffix, and then every URL below must use the real domain)
- Redirect URIs to register:
  - Google (console.cloud.google.com → APIs & Services → Credentials → OAuth client, Web): `https://fair-fare.vercel.app/api/auth/oauth/google/callback`
  - Microsoft (Entra ID → App registrations → Web): `https://fair-fare.vercel.app/api/auth/oauth/microsoft/callback`
  - X (developer.x.com → app → User authentication, OAuth 2.0, Web App/confidential): callback `https://fair-fare.vercel.app/api/auth/oauth/x/callback`, website `https://fair-fare.vercel.app`
- Privacy policy URL for these consoles: `https://fair-fare.vercel.app/legal/privacy`; terms: `https://fair-fare.vercel.app/legal/terms`

## 3. After the domain is live
- Set backend `PUBLIC_URL=https://yourdomain` and register these redirect URIs with each provider:
  `https://yourdomain/api/auth/oauth/google/callback`, `.../microsoft/callback`, `.../x/callback`.
- WhatsApp (Meta Cloud API): create a business account, add a phone number, and get these two templates approved
  - `farefair_verify_code` (Authentication/Utility), body: `Your FareFair code is {{1}}.`
  - `farefair_price_alert` (Utility), body: `FareFair alert: {{1}} on {{2}} is now {{3}} (your target {{4}}). Prices can change. Reply STOP to opt out.`
  then set `WHATSAPP_TOKEN` (permanent system-user token) and `WHATSAPP_PHONE_NUMBER_ID`.
- Free tiers sleep: a sleeping API makes the first search slow. Use a paid always-on instance for launch.
- Search streams results with Server-Sent Events through Vercel's proxy; if you see buffering or timeouts, point the frontend at the API's domain directly for `/api/search/stream` (CORS_ORIGINS is already supported).


## Optional: Google Flights through SerpApi
Set `SERPAPI_KEY` and `ENABLE_SERPAPI_GOOGLE_FLIGHTS=true` on the backend (Render). SerpApi scrapes Google Flights and Google is suing
SerpApi (Dec 2025), so this breaks FareFair's original "no scraping" rule. Get legal advice before launching with it enabled.
