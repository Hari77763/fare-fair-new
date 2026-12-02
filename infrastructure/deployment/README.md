# Deployment notes
- Put the frontend and API behind one HTTPS reverse proxy (Caddy/nginx/Cloudflare). Let the proxy gzip; do not buffer `/api/search/stream` (SSE) — send `X-Accel-Buffering: no` (already set).
- Production env: `ENVIRONMENT=production`, strong `JWT_SECRET`, `PAYMENT_WEBHOOK_SECRET`, a persisted `CREDENTIALS_KEY` (Fernet), `DEV_RETURN_OTP=false`, `DEV_RETURN_RESET_TOKEN=false`, real `DATABASE_URL`/`REDIS_URL`, `CORS_ORIGINS` set to your domain.
- Demo accounts are only seeded when `ENVIRONMENT=development`.
- Replace the in-process rate limiter with Redis-backed limits when running more than one API instance.
- Set `PAYMENTS_MODE` only after a real gateway adapter is built; `simulated` must never be used in production.
- Back up PostgreSQL; rotate the credentials key by re-encrypting `suppliers.encrypted_credentials`.
