"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { clock, dur, day, inr } from "@/lib/format";
import { Chip, ErrorBox, PriceBreakdown, SimBadge, SimNotice, Spinner, TrustBadge, VerifyBadge } from "@/components/ui";

export default function OfferPage() {
  const { offerId } = useParams<{ offerId: string }>();
  const [d, setD] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  useEffect(() => { api(`/offers/${offerId}`).then(setD).catch((e) => setErr(e.message)); }, [offerId]);
  const verify = async () => {
    setBusy(true); setMsg(""); setErr("");
    try { const r = await api(`/offers/${offerId}/verify`, { method: "POST" }); setD(r.detail); setMsg(r.status === "verified" ? (r.price_changed ? `Price updated by the seller to ${inr(r.new_total)}.` : "The seller confirmed this price just now.") : r.status === "unavailable" ? "This fare is no longer available." : "Could not confirm right now."); }
    catch (e: any) { setErr(e.message); } setBusy(false);
  };
  if (err && !d) return <div className="container-x py-10"><ErrorBox msg={err} /></div>;
  if (!d) return <div className="container-x py-10"><Spinner /></div>;
  const o = d.selected, j = d.journey, fare = o.fare;
  const unavailable = o.verification_status === "unavailable";
  return (
    <div className="container-x grid gap-6 py-8 lg:grid-cols-[1fr_360px]">
      <div className="space-y-5">
        <button className="text-sm text-brand" onClick={() => history.back()}>← Back to results</button>
        {o.is_simulated && <SimNotice />}
        <section className="card p-5">
          <h1 className="text-2xl font-semibold">{j.origin} → {j.destination}</h1>
          <p className="text-mute">{day(j.departure_local)} · {dur(j.duration_minutes)} · {j.stops === 0 ? "Non-stop" : `${j.stops} stop(s)`}</p>
          <ol className="mt-4 space-y-4">{j.segments.map((s: any, i: number) => (
            <li key={i}>
              {s.layover_before_minutes != null && <div className="mb-2 rounded-lg bg-warn-50 px-3 py-1 text-xs text-warn">{dur(s.layover_before_minutes)} layover{s.terminal_change ? " · terminal change" : ""}</div>}
              <div className="grid grid-cols-[70px_1fr] gap-3">
                <div className="font-display text-xl font-semibold">{clock(s.departure_local)}</div><div><b>{s.origin_city}</b> ({s.origin}) {s.origin_terminal && <span className="text-mute">· {s.origin_terminal}</span>}</div>
                <div className="text-xs text-mute">{dur(s.duration_minutes)}</div><div className="text-sm text-mute">{s.airline_name} {s.flight_number} · {s.aircraft}</div>
                <div className="font-display text-xl font-semibold">{clock(s.arrival_local)}</div><div><b>{s.destination_city}</b> ({s.destination}) {s.destination_terminal && <span className="text-mute">· {s.destination_terminal}</span>}</div>
              </div></li>))}</ol>
        </section>
        <section className="card p-5">
          <h2 className="mb-3 text-lg font-semibold">{fare.fare_family} fare</h2>
          <ul className="grid gap-2 text-sm sm:grid-cols-2">
            <li>Checked bag: <b>{fare.checked_bag_kg ? `${fare.checked_bag_kg} kg` : "not included"}</b></li><li>Cabin bag: <b>{fare.cabin_bag_kg} kg</b></li>
            <li>Refund: <b>{fare.refundable ? (fare.cancellation_fee != null ? `allowed, fee ${inr(fare.cancellation_fee)}` : "allowed") : "not allowed"}</b></li>
            <li>Changes: <b>{fare.changeable ? (fare.change_fee != null ? `allowed, fee ${inr(fare.change_fee)}` : "allowed") : "not allowed"}</b></li>
            <li>Meal: <b>{fare.meals_included ? "included" : "not included"}</b></li><li>Seat selection: <b>{fare.seat_selection_included ? "included" : "paid"}</b></li></ul>
          {Object.entries(d.fare_rules).map(([k, v]) => <p key={k} className="mt-3 text-sm text-mute">{String(v)}</p>)}
        </section>
        <section className="card p-5">
          <h2 className="mb-3 text-lg font-semibold">Other sellers for this flight</h2>
          <ul className="space-y-2">{j.fare_products.flatMap((f: any) => f.offers.map((x: any) => ({ ...x, family: f.fare_family }))).sort((a: any, b: any) => a.price.total - b.price.total).map((x: any) => (
            <li key={x.offer_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line p-3 text-sm">
              <span className="flex flex-wrap items-center gap-2"><b>{x.seller_name}</b><Chip tone="mute">{x.family}</Chip><TrustBadge t={x.trust} /></span>
              <span className="flex items-center gap-3"><b>{inr(x.price.total)}</b>{x.offer_id !== o.offer_id && <Link href={`/flights/${x.offer_id}`}>View</Link>}</span></li>))}</ul>
        </section>
      </div>
      <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
        <div className="card p-5">
          <div className="mb-1 flex flex-wrap items-center gap-2"><span className="font-semibold">{o.seller_name}</span><TrustBadge t={o.trust} />{o.is_simulated && <SimBadge />}</div>
          <div className="mb-3 flex items-center gap-2 text-xs text-mute"><VerifyBadge s={o.verification_status} />{o.last_checked_at && <span>checked {Math.max(0, Math.round(o.age_seconds / 60))} min ago</span>}</div>
          <PriceBreakdown p={o.price} />
          {o.warnings?.map((w: string) => <p key={w} className="mt-2 text-xs text-warn">{w}</p>)}
          <button className="btn-ghost mt-4 w-full" onClick={verify} disabled={busy}>{busy ? "Checking with seller…" : "Re-check price with seller"}</button>
          {msg && <p role="status" className="mt-2 text-sm text-ok">{msg}</p>}{err && <div className="mt-2"><ErrorBox msg={err} /></div>}
          {d.redirect.bookable_on_farefair
            ? <Link href={`/book?offers=${o.offer_id}&adults=${pax(d.pax_key, 0)}&children=${pax(d.pax_key, 1)}&infants=${pax(d.pax_key, 2)}`} aria-disabled={unavailable} className={`btn-primary mt-3 w-full text-white no-underline ${unavailable ? "pointer-events-none opacity-50" : ""}`}>Continue to booking</Link>
            : d.redirect.url ? <a href={d.redirect.url} target="_blank" rel="noopener noreferrer" className="btn-primary mt-3 w-full text-white no-underline">Check price and book on {d.redirect.seller} ↗</a>
            : <p className="mt-3 text-sm text-mute">Booking link unavailable.</p>}
          <p className="mt-3 text-xs text-mute">{d.redirect.message}</p>
        </div>
      </aside>
    </div>
  );
}
const pax = (k: string, i: number) => Number(k.split("-")[i] || (i === 0 ? 1 : 0));
