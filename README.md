# FareFair

India-first flight metasearch: two rankings (absolute cheapest, cheapest trusted), full price transparency, no platform fee, no paid placement, no false live prices.

**Stack:** Next.js 14 + React + TypeScript + Tailwind + Recharts · FastAPI + SQLAlchemy + Pydantic · PostgreSQL (SQLite in dev) · Redis · Celery · XGBoost/scikit-learn · Docker.

## Run locally
```bash
# backend
cd backend && pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000      # creates + seeds the dev database
python -m pytest -q tests                        # 8 tests

# frontend (new terminal)
cd frontend && npm install && npm run dev       # http://localhost:3000 (proxies /api to :8000)

# ML (optional)
python -m ml.training.train                      # trains on SYNTHETIC data unless real history exists

# everything with Docker
docker compose up --build
```
Dev demo logins (only when `ENVIRONMENT=development`): `admin@example.com / Admin#12345`, `support@example.com / Support#12345`, `demo@example.com / Demo#12345`.

## Features
Search (one-way, round-trip, multi-city, nearby airports, flexible dates, self-transfer combinations, streaming results, filters/sorts, compare) · two rankings with trust labels · price breakdown + verification · booking (passengers, seats with atomic holds, add-ons, coupons, GST details) · simulated payments with signed webhooks · e-ticket, invoice, cancel/refund quote, change request · price alerts, fare trends, explore, planner, flight tracker · accounts (email, OTP, Google, MFA, loyalty, saved passengers) · groups · help centre + rule-based chatbot with human escalation · admin console (stats, bookings, suppliers + trust, coupons, banners, tickets, audit log, CSV export).

## Connecting real data
Copy `backend/.env.example` to `backend/.env` and fill in what you have:
- **Real fares + redirect to the seller:** `TRAVELPAYOUTS_TOKEN` (+ `TRAVELPAYOUTS_MARKER`). Direct flights only; fares are *recently found* prices from the Aviasales index, always shown as "Needs refresh", with a link to the seller who owns price, times, delays and cancellations.
- **Real-time pricing (GDS):** `AMADEUS_CLIENT_ID` / `AMADEUS_CLIENT_SECRET`.
- **Remove demo data:** `ENABLE_SIMULATED_SUPPLIERS=false` (and disable the `sim_*` suppliers in Admin).
- **Live tracking:** the Track page shows live aircraft from OpenSky (free). Each aircraft and flight lookup links to FlightRadar24.
- **Social sign-in:** Google, Microsoft and X work once their client id/secret are set (see `.env.example`; set `PUBLIC_URL` to your site and register `{PUBLIC_URL}/api/auth/oauth/<provider>/callback` as the redirect URI). Apple is not enabled yet. Email and mobile OTP always work.
A signed-out visitor sees a dismissible sign-in prompt after 90 s, and again every 4 minutes until they sign in.

## What is simulated (and labelled as such)
All flight data comes from five demo suppliers; payments use a simulated gateway; flight tracking is simulated unless `FLIGHT_STATUS_PROVIDER=aviationstack`. The ML model is trained on synthetic data until real observations accumulate. Simulated bookings issue no real tickets.

## Before a real launch
- Sign supplier agreements and add real adapters (Amadeus adapter is included; needs credentials).
- Integrate a real payment gateway and keep webhook signature checks.
- Get legal review of: the 2026 Gazette provisions on metasearch fare disclosure, and the DGCA refund rules effective 26 Mar 2026 (refund quotes here follow generic fare rules, not a legal reading), plus DPDP Act privacy obligations.
- Production hardening: Redis rate limits, secret management, backups, monitoring, penetration test.
