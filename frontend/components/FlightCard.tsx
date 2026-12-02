"use client";
import { useState } from "react";
import Link from "next/link";
import { clock, dur, inr, stopsLabel } from "@/lib/format";
import { Price } from "./motion";
import { Chip, PriceBreakdown, SimBadge, TrustBadge, VerifyBadge } from "./ui";

export default function FlightCard({ j, selectedOffer, onSelect, compare, onCompare, selectable }: {
  j: any; selectedOffer?: number | null; onSelect?: (offerId: number) => void; compare?: boolean; onCompare?: (offerId: number) => void; selectable?: boolean }) {
  const [open, setOpen] = useState(false);
  const [fareIdx, setFareIdx] = useState(0);
  const first = j.segments[0], last = j.segments[j.segments.length - 1];
  const fares = j.fare_products;
  const fare = fares[Math.min(fareIdx, fares.length - 1)];
  const offers = [...fare.offers].sort((a: any, b: any) => a.price.total - b.price.total);
  const cheapestId = j.best_offer_id, trustedId = j.best_trusted_offer_id;
  return (
    <article className="card lift spot fade-up overflow-hidden">
      <div className="grid gap-4 p-4 sm:grid-cols-[1.4fr_1fr_auto] sm:items-center">
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2 text-sm text-mute">
            <span className="font-medium text-ink">{j.airline_names.join(" + ")}</span><span>{j.segments.map((s: any) => s.flight_number).join(", ")}</span>
            {j.journey_type === "self_transfer" && <Chip tone="warn">Self-transfer</Chip>}
          </div>
          <div className="flex items-center gap-3">
            <div className="text-center"><div className="font-display text-2xl font-semibold">{clock(first.departure_local)}</div><div className="text-xs text-mute">{first.origin}</div></div>
            <div className="min-w-[90px] flex-1 text-center text-xs text-mute">
              <div>{dur(j.duration_minutes)}</div><div className="flight-line" /><div>{stopsLabel(j.stops)}{j.stops > 0 && ` · ${j.segments.slice(0, -1).map((s: any) => s.destination).join(", ")}`}</div></div>
            <div className="text-center"><div className="font-display text-2xl font-semibold">{clock(last.arrival_local)}</div><div className="text-xs text-mute">{last.destination}</div></div>
          </div>
        </div>
        <div className="text-sm text-mute">
          <div>{fare.fare_family} fare · {fare.checked_bag_kg ? `${fare.checked_bag_kg} kg checked` : "No checked bag"}</div>
          <div>{fare.refundable ? "Refundable" : "Non-refundable"}{fare.changeable ? " · Changeable" : ""}</div>
          <div className="mt-1 flex flex-wrap gap-1">
            {j.best_offer_id && fare.offers.some((o: any) => o.offer_id === cheapestId) && <Chip tone="brand">Cheapest</Chip>}
            {fare.offers.some((o: any) => o.offer_id === trustedId) && <Chip tone="ok">Cheapest trusted</Chip>}
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs text-mute">from</div>
          <Price minor={offers[0].price.total} className="block font-display text-2xl font-bold" />
          <div className="text-xs text-mute">total, all taxes</div>
          <button className="btn-ghost mt-2 !py-1.5 text-xs" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide" : `${j.offer_count} offers`}</button>
        </div>
      </div>
      {j.warnings?.length > 0 && <div className="border-t border-line bg-warn-50 px-4 py-2 text-xs text-warn">{j.warnings.join(" · ")}</div>}
      {open && (
        <div className="expand border-t border-line bg-mist/60 p-4">
          {fares.length > 1 && (
            <div className="mb-3 flex flex-wrap gap-2">{fares.map((f: any, i: number) => (
              <button key={f.fare_product_id} onClick={() => setFareIdx(i)} className={`rounded-full px-3 py-1 text-xs font-medium ${i === fareIdx ? "bg-navy text-white" : "bg-white text-mute border border-line"}`}>
                {f.fare_family} · {inr(Math.min(...f.offers.map((o: any) => o.price.total)))}</button>))}</div>)}
          <ul className="space-y-2">
            {offers.map((o: any) => (
              <li key={o.offer_id} className={`rounded-xl border bg-white p-3 ${selectedOffer === o.offer_id ? "border-brand ring-2 ring-brand/20" : "border-line"}`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2"><span className="font-medium"><span className="text-mute">on </span>{o.seller_name}</span><TrustBadge t={o.trust} /><VerifyBadge s={o.verification_status} />{o.is_simulated && <SimBadge />}{!o.is_simulated && !o.bookable_on_farefair && <Chip tone="mute">Books on seller&apos;s site ↗</Chip>}</div>
                    {o.warnings?.length > 0 && <div className="text-xs text-warn">{o.warnings[0]}</div>}
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="text-right"><div className="font-semibold">{inr(o.price.total)}</div></div>
                    {onCompare && <button className={`btn-ghost !py-1.5 text-xs ${compare ? "border-brand" : ""}`} onClick={() => onCompare(o.offer_id)}>Compare</button>}
                    {selectable ? <button className="btn-primary !py-1.5 text-xs" onClick={() => onSelect?.(o.offer_id)}>{selectedOffer === o.offer_id ? "Selected" : "Select"}</button>
                      : <Link href={`/flights/${o.offer_id}`} className="btn-primary !py-1.5 text-xs text-white no-underline">View</Link>}
                  </div>
                </div>
                <details className="mt-2 text-xs"><summary className="cursor-pointer text-brand">Price breakdown</summary><div className="mt-2 max-w-xs"><PriceBreakdown p={o.price} /></div></details>
              </li>))}
          </ul>
        </div>)}
    </article>
  );
}
