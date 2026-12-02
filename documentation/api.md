# FareFair API

Base URL: `/api` (the Next.js app proxies `/api/*` to FastAPI; interactive docs at `http://localhost:8000/docs`).
Auth: `Authorization: Bearer <token>` from `POST /api/auth/login` (returns `{token, user}`). Guests may search and book; bookings are retrieved with the reference plus the contact email.
Money: integer minor units (paise). Times: ISO 8601; segments include local time with offset.

Key behaviours
- `POST /search` returns `journeys` (each with `fare_products` → `offers`) and `rankings.absolute_cheapest` / `rankings.cheapest_trusted`. Totals are `base_fare + taxes + supplier_fee + payment_fee + other_mandatory_fees`; `farefair_fee` is always 0.
- `GET /search/stream` is Server-Sent Events: `start`, `supplier`, `results`, `done`. Slow suppliers never block faster ones.
- Every offer carries `is_simulated`, `last_checked_at`, `age_seconds`, `verification_status` (`verified | needs_refresh | unavailable`) and `trust` (`Trusted seller | Below trust threshold | Not yet rated`).
- `POST /offers/{id}/verify` revalidates with the supplier. Bookings revalidate again; a changed price returns `409 price_changed`.
- Booking is `pending` until the **signed** payment webhook is verified, then `ticketed`. `POST /payments/{id}/simulate` exists only when `PAYMENTS_MODE=simulated`.
- Idempotency keys (min. 8 chars) are required on booking and payment creation.
- Admin routes need role `admin` (or `support` for read access); every change is audit-logged.

## Routes
| Method | Path |
|---|---|
| GET | `/api/addons` |
| GET | `/api/admin/airlines` |
| GET | `/api/admin/airports` |
| POST | `/api/admin/airports` |
| GET | `/api/admin/audit-logs` |
| GET | `/api/admin/banners` |
| POST | `/api/admin/banners` |
| DELETE | `/api/admin/banners/{bid}` |
| GET | `/api/admin/bookings` |
| GET | `/api/admin/coupons` |
| POST | `/api/admin/coupons` |
| PATCH | `/api/admin/coupons/{cid}` |
| GET | `/api/admin/export/bookings.csv` |
| GET | `/api/admin/payments` |
| GET | `/api/admin/refunds` |
| GET | `/api/admin/stats` |
| GET | `/api/admin/suppliers` |
| PATCH | `/api/admin/suppliers/{sid}` |
| GET | `/api/admin/tickets` |
| PATCH | `/api/admin/tickets/{tid}` |
| GET | `/api/admin/users` |
| PATCH | `/api/admin/users/{uid}` |
| GET | `/api/airports` |
| GET | `/api/airports/{iata}` |
| POST | `/api/auth/google` |
| POST | `/api/auth/login` |
| POST | `/api/auth/mfa/enable` |
| POST | `/api/auth/mfa/setup` |
| POST | `/api/auth/otp/request` |
| POST | `/api/auth/otp/verify` |
| POST | `/api/auth/password/forgot` |
| POST | `/api/auth/password/reset` |
| POST | `/api/auth/register` |
| GET | `/api/banners` |
| POST | `/api/bookings` |
| GET | `/api/bookings` |
| POST | `/api/bookings/lookup` |
| GET | `/api/bookings/{reference}` |
| POST | `/api/bookings/{reference}/cancel` |
| GET | `/api/bookings/{reference}/cancellation-quote` |
| POST | `/api/bookings/{reference}/change-request` |
| GET | `/api/bookings/{reference}/invoice` |
| GET | `/api/bookings/{reference}/ticket` |
| GET | `/api/compare` |
| POST | `/api/coupons/validate` |
| GET | `/api/currencies` |
| POST | `/api/groups` |
| GET | `/api/groups` |
| POST | `/api/groups/join/{share_code}` |
| GET | `/api/health` |
| GET | `/api/insights/explore` |
| POST | `/api/insights/plan` |
| GET | `/api/insights/trends` |
| GET | `/api/me` |
| PATCH | `/api/me` |
| GET | `/api/me/alerts` |
| POST | `/api/me/alerts` |
| POST | `/api/me/alerts/check` |
| DELETE | `/api/me/alerts/{alert_id}` |
| GET | `/api/me/dashboard` |
| GET | `/api/me/loyalty` |
| GET | `/api/me/notifications` |
| GET | `/api/me/passengers` |
| POST | `/api/me/passengers` |
| DELETE | `/api/me/passengers/{pid}` |
| GET | `/api/me/saved-searches` |
| POST | `/api/me/saved-searches` |
| DELETE | `/api/me/saved-searches/{sid}` |
| GET | `/api/meta` |
| GET | `/api/offers/{offer_id}` |
| GET | `/api/offers/{offer_id}/seatmap` |
| POST | `/api/offers/{offer_id}/verify` |
| POST | `/api/payments/initiate` |
| GET | `/api/payments/{payment_id}` |
| POST | `/api/payments/{payment_id}/simulate` |
| GET | `/api/routes/popular` |
| POST | `/api/search` |
| GET | `/api/search/combinations` |
| GET | `/api/search/flex` |
| GET | `/api/search/stream` |
| GET | `/api/search/{search_id}` |
| POST | `/api/support/chat` |
| GET | `/api/support/faq` |
| POST | `/api/support/tickets` |
| GET | `/api/support/tickets` |
| GET | `/api/tracker/{flight_number}` |
| POST | `/api/webhooks/payments` |
