import datetime as dt
import json

from app.core.security import sign_payload

D = (dt.date.today() + dt.timedelta(days=20)).isoformat()
PAX = [{"type": "adult", "first_name": "Test", "last_name": "User", "date_of_birth": "2000-01-01", "gender": "male", "nationality": "IN"}]


def search(c, adults=1):
    return c.post("/api/search", json={"origin": "AMD", "destination": "DEL", "departure_date": D, "adults": adults}).json()


def book(c, oid, key, pax=PAX):
    r = _book(c, oid, key, pax)
    if r.status_code == 409 and "price_changed" in r.text:  # the seller confirmed a new price; the customer accepts and retries
        r = _book(c, oid, key + "r", pax)
    return r


def _book(c, oid, key, pax=PAX):
    return c.post("/api/bookings", json={"offer_ids": [oid], "passengers": pax, "contact_email": "t@example.com",
                                          "contact_phone": "9999999999", "idempotency_key": key, "accept_terms": True})


def test_two_rankings_differ_in_meaning(client):
    r = search(client)["rankings"]
    cheap, trusted = r["absolute_cheapest"], r["cheapest_trusted"]
    assert cheap["total"] <= trusted["total"]
    assert trusted["trust_label"] == "Trusted seller"
    assert cheap["is_simulated"] and trusted["is_simulated"]


def test_no_platform_fee_and_labels(client):
    s = search(client)
    for j in s["journeys"]:
        for fg in j["fare_products"]:
            for o in fg["offers"]:
                assert o["price"]["total"] == o["price"]["base_fare"] + o["price"]["taxes"] + o["price"]["supplier_fee"] + o["price"]["payment_fee"] + o["price"]["other_mandatory_fees"]


def test_booking_idempotent_and_payment_webhook(client):
    oid = search(client)["rankings"]["cheapest_trusted"]["offer_id"]
    a, b = book(client, oid, "idem-key-0001"), book(client, oid, "idem-key-0001")
    assert a.status_code == 200 and a.json()["reference"] == b.json()["reference"]
    ref = a.json()["reference"]
    p = client.post("/api/payments/initiate", json={"booking_reference": ref, "method": "upi", "idempotency_key": "pay-key-0001"}).json()
    # booking must NOT be confirmed before a verified webhook
    assert client.get(f"/api/bookings/{ref}", params={"email": "t@example.com"}).json()["status"] == "pending"
    assert client.post("/api/webhooks/payments", content=b"{}", headers={"x-signature": "bad"}).status_code == 400
    assert client.post(f"/api/payments/{p['payment_id']}/simulate", params={"outcome": "success"}).json()["booking_status"] == "ticketed"
    # replaying the same event does not double-process
    again = client.post(f"/api/payments/{p['payment_id']}/simulate", params={"outcome": "success"})
    assert again.status_code in (200, 409)
    got = client.get(f"/api/bookings/{ref}", params={"email": "t@example.com"}).json()
    assert got["status"] == "ticketed" and got["totals"]["farefair_fee"] == 0


def test_booking_access_requires_email(client):
    oid = search(client)["rankings"]["cheapest_trusted"]["offer_id"]
    ref = book(client, oid, "idem-key-0002").json()["reference"]
    assert client.get(f"/api/bookings/{ref}").status_code in (401, 403, 404)
    assert client.get(f"/api/bookings/{ref}", params={"email": "wrong@example.com"}).status_code in (401, 403, 404)


def test_seat_cannot_be_double_booked(client):
    seat = {"passenger_index": 0, "segment_position": 0, "seat": "12A"}
    def mk(oid, key):
        return client.post("/api/bookings", json={"offer_ids": [oid], "passengers": PAX, "contact_email": "s@example.com",
                           "contact_phone": "9999999999", "idempotency_key": key, "accept_terms": True, "seats": [seat]})
    first = None
    for i in range(6):  # simulated suppliers randomly drift/withdraw a fare; retry with a fresh search
        oid = search(client)["rankings"]["cheapest_trusted"]["offer_id"]
        first = mk(oid, f"seat-key-a{i:04d}")
        if first.status_code == 200:
            break
    assert first.status_code == 200
    second = mk(oid, "seat-key-b0001")
    assert second.status_code == 409


def test_cancel_quote_and_refund(client):
    oid = search(client)["rankings"]["cheapest_trusted"]["offer_id"]
    ref = book(client, oid, "idem-key-0003").json()["reference"]
    p = client.post("/api/payments/initiate", json={"booking_reference": ref, "method": "card", "idempotency_key": "pay-key-0003"}).json()
    client.post(f"/api/payments/{p['payment_id']}/simulate", params={"outcome": "success"})
    q = client.get(f"/api/bookings/{ref}/cancellation-quote", params={"email": "t@example.com"}).json()
    assert 0 <= q["total_refund"] <= q["total_refund"] + q["total_fees_retained"]
    c = client.post(f"/api/bookings/{ref}/cancel", params={"email": "t@example.com"}).json()
    assert c["status"] == "cancelled" and c["refund"]["amount"] == q["total_refund"]


def test_admin_rbac(client):
    assert client.get("/api/admin/stats").status_code == 401
    t = client.post("/api/auth/login", json={"email": "demo@example.com", "password": "Demo#12345"}).json()["token"]
    assert client.get("/api/admin/stats", headers={"authorization": f"Bearer {t}"}).status_code == 403


def test_chatbot_escalates_and_never_promises(client):
    assert client.post("/api/support/chat", json={"message": "I want a human agent"}).json()["escalate"] is True
    r = client.post("/api/support/chat", json={"message": "how do refunds work, will I get my money back"}).json()
    assert "cannot promise" in r["reply"]


_ = (json, sign_payload)


def test_social_providers_and_oauth_guards(client):
    p = client.get("/api/auth/providers").json()
    assert p["email"] is True and p["apple"] is False
    r = client.get("/api/auth/oauth/x/start", follow_redirects=False)
    assert r.status_code == 302 and "login?error" in r.headers["location"]  # not configured -> friendly error, no crash
    bad = client.get("/api/auth/oauth/google/callback?code=a&state=forged", follow_redirects=False)
    assert "login?error" in bad.headers["location"]  # forged state is rejected


def test_travelpayouts_normalizes_only_direct_known_flights(monkeypatch):
    from datetime import date
    from app.core.config import get_settings
    monkeypatch.setenv("TRAVELPAYOUTS_TOKEN", "t")
    monkeypatch.setenv("TRAVELPAYOUTS_MARKER", "42")
    get_settings.cache_clear()
    from app.suppliers.base import SearchQuery
    from app.suppliers.travelpayouts import TravelpayoutsSupplier
    s = TravelpayoutsSupplier()
    raw = {"success": True, "data": [
        {"price": 4321, "airline": "6E", "flight_number": "2045", "departure_at": "2026-12-13T07:10:00+05:30", "transfers": 0, "duration_to": 125, "link": "/search/X?t=1"},
        {"price": 5000, "airline": "6E", "departure_at": "2026-12-13T07:10:00+05:30", "transfers": 1},
        {"price": 1, "airline": "ZZ", "departure_at": "2026-12-13T07:10:00+05:30", "transfers": 0}]}
    out = s.normalize(raw, SearchQuery("AMD", "DEL", date(2026, 12, 13), 1, 0, 0, "economy"))
    assert len(out) == 1 and out[0].total_price == 432100 and out[0].booking_url.endswith("marker=42")
    get_settings.cache_clear()


def test_fare_calendar_and_whatsapp_optin(client):
    month = (dt.date.today() + dt.timedelta(days=30)).strftime("%Y-%m")
    cal = client.get("/api/search/calendar", params={"origin": "AMD", "destination": "DEL", "month": month}).json()
    assert cal["days"] and cal["stats"]["min"] <= cal["stats"]["max"]
    t = client.post("/api/auth/login", json={"email": "demo@example.com", "password": "Demo#12345"}).json()["token"]
    h = {"authorization": f"Bearer {t}"}
    assert client.post("/api/me/whatsapp", json={"number": "+919876543210", "consent": False}, headers=h).status_code == 400
    start = client.post("/api/me/whatsapp", json={"number": "+919876543210", "consent": True}, headers=h).json()
    assert client.post("/api/me/whatsapp/verify", json={"code": "000000"}, headers=h).status_code == 400
    assert client.post("/api/me/whatsapp/verify", json={"code": start["dev_code"]}, headers=h).json()["connected"] is True
    a = client.post("/api/me/alerts", json={"origin": "AMD", "destination": "DEL", "departure_date": (dt.date.today() + dt.timedelta(days=25)).isoformat(),
                                            "target_price": 99999999, "notify_whatsapp": True}, headers=h).json()
    assert a["notify_whatsapp"] is True
    assert client.delete("/api/me/whatsapp", headers=h).json()["connected"] is False


def test_source_filter_and_handoff(client):
    s = search(client)
    sid = s.get("search_id") or s["search"]["id"]
    offers = [o for j in s["journeys"] for fg in j["fare_products"] for o in fg["offers"]]
    name = offers[0]["seller_name"]
    r = client.get(f"/api/search/{sid}", params=[("sources", name)]).json()
    got = {o["seller_name"] for j in r["journeys"] for fg in j["fare_products"] for o in fg["offers"]}
    assert got == {name}
    h = client.get("/api/handoff", params=[("offer_ids", offers[0]["offer_id"])]).json()
    assert h["legs"][0]["seller"] == name and h["combined_url"] is None and "never redirects" in h["note"]


def test_serpapi_adapter_is_opt_in_and_normalizes(monkeypatch):
    import pytest
    from datetime import date
    from app.core.config import get_settings
    from app.suppliers.base import SearchQuery, SupplierNotConfigured
    from app.suppliers.serpapi_flights import SerpApiGoogleFlightsSupplier
    monkeypatch.setenv("SERPAPI_KEY", "k"); monkeypatch.delenv("ENABLE_SERPAPI_GOOGLE_FLIGHTS", raising=False)
    get_settings.cache_clear()
    with pytest.raises(SupplierNotConfigured):
        SerpApiGoogleFlightsSupplier()
    monkeypatch.setenv("ENABLE_SERPAPI_GOOGLE_FLIGHTS", "true"); get_settings.cache_clear()
    s = SerpApiGoogleFlightsSupplier()
    f = {"departure_airport": {"id": "AMD", "time": "2026-12-13 07:10"}, "arrival_airport": {"id": "DEL", "time": "2026-12-13 09:15"}, "flight_number": "6E 2045", "airplane": "A320"}
    raw = {"search_metadata": {"google_flights_url": "https://www.google.com/travel/flights?x=1"},
           "best_flights": [{"flights": [f], "price": 4321}], "other_flights": [{"flights": [{**f, "flight_number": "ZZ 1"}], "price": 1}, {"price": 5}]}
    out = s.normalize(raw, SearchQuery("AMD", "DEL", date(2026, 12, 13), 2, 0, 0, "economy"))
    assert len(out) == 1 and out[0].total_price == 4321 * 100 * 2 and out[0].booking_url.startswith("https://www.google.com/travel")
    get_settings.cache_clear()
