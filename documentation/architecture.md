# FareFair architecture

FareFair is an independent, India-first flight metasearch. It owns search, comparison, ranking and price transparency; suppliers own inventory and fares.

## Locked decisions
1. **No scraping.** Only authorised APIs, feeds and partner integrations.
2. **No artificial "cheapest".** Two separate rankings: *absolute cheapest* and *cheapest trusted*. No paid placement; the admin API has no field that can boost a supplier.
3. **No false live prices.** Simulated results are labelled; real results show source and freshness; cached data is never "Verified".

## Components
```
Next.js (frontend/)  ──/api──►  FastAPI (backend/app)
                                  ├─ api/            routers (auth, flights, bookings, user, insights, support, admin)
                                  ├─ search/         fan-out, SSE streaming, flexible dates, self-transfer combos
                                  ├─ suppliers/      adapters behind one interface (+ circuit breaker, timeouts)
                                  ├─ deduplication/  journey / fare-product / seller-offer fingerprints
                                  ├─ pricing/        P_total = base + taxes + mandatory fees
                                  ├─ ranking/        filters, sorts, trust scoring, two rankings
                                  ├─ verification/   Verified | Needs refresh | Unavailable
                                  ├─ services/       bookings, seats, payments (signed webhooks), notifications
                                  └─ notifications/  price-alert evaluation
PostgreSQL (SQLite in dev) · Redis cache (in-memory fallback) · Celery worker + beat
ml/  XGBoost price model + IsolationForest anomaly + statistical fallback
```

## Search pipeline
Normalise query → expand nearby airports/city codes → fan out to enabled suppliers concurrently (per-supplier timeout and circuit breaker) → normalise to `OfferDTO` → fingerprint and dedupe (one journey, many fare products, many seller offers) → price → rank → stream partial results.

## Trust score
`0.30 price accuracy + 0.25 booking completion + 0.20 complaints + 0.15 refund support + 0.10 identity`. A supplier is "trusted" only with ≥50 evidence events **and** score ≥ 0.75; otherwise "Not yet rated" or "Below trust threshold".

## Booking integrity
Seat holds use a unique constraint on (journey, segment, seat) so two buyers cannot hold one seat; holds expire after 15 minutes. Booking and payment writes are idempotent. Payment confirmation happens only after HMAC signature verification of the gateway webhook, and webhook events are de-duplicated. States: booking `pending → confirmed → ticketed | failed | cancelled | changed | refunded`; payment `initiated → pending → succeeded | failed | reversed | refunded`.

## Security
HTTPS (proxy), JWT auth, scrypt password hashing, optional TOTP MFA, Fernet encryption of supplier credentials and passport numbers, rate limiting, audit logs, role-based admin access, security headers, no secrets returned by any endpoint.

## Honest limits
Real supplier data needs credentials and commercial agreements (Amadeus adapter included; Travelport and Skyscanner are stubs). Payments are simulated. See README for the legal checks required before launch.
