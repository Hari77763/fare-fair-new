"use client";
import { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import LegResults from "@/components/LegResults";
import SearchForm from "@/components/SearchForm";
import { day } from "@/lib/format";
import { api } from "@/lib/api";
import { PriceBreakdown, TrustBadge, VerifyBadge } from "@/components/ui";

function Inner() {
  const sp = useSearchParams(); const router = useRouter();
  const trip = sp.get("trip") || "oneway";
  const adults = Number(sp.get("adults") || 1), children = Number(sp.get("children") || 0), infants = Number(sp.get("infants") || 0), cabin = sp.get("cabin") || "economy";
  const legs = useMemo(() => {
    if (trip === "multi") { try { return JSON.parse(sp.get("legs") || "[]").map((l: any) => ({ origin: l.origin, destination: l.destination, date: l.date })); } catch { return []; } }
    const o = sp.get("origin") || "AMD", d = sp.get("destination") || "DEL", dt = sp.get("date") || "";
    const out = [{ origin: o, destination: d, date: dt }];
    if (trip === "round" && sp.get("ret")) out.push({ origin: d, destination: o, date: sp.get("ret")! });
    return out;
  }, [sp, trip]);
  const [active, setActive] = useState(0);
  const [picked, setPicked] = useState<Record<number, number>>({});
  const [compare, setCompare] = useState<number[]>([]);
  const [cmp, setCmp] = useState<any[] | null>(null);
  const toggle = (id: number) => setCompare((c) => c.includes(id) ? c.filter((x) => x !== id) : c.length >= 4 ? c : [...c, id]);
  const multi = legs.length > 1;
  const ready = legs.every((_: any, i: number) => picked[i]);
  const [hand, setHand] = useState<any>(null);
  const [handErr, setHandErr] = useState("");
  const offerIds = legs.map((_: any, i: number) => picked[i]);
  const proceed = async () => {
    setHandErr("");
    try {
      const h = await api(`/handoff?${offerIds.map((o: number) => `offer_ids=${o}`).join("&")}&adults=${adults}&children=${children}&infants=${infants}`);
      if (h.any_simulated) router.push(`/book?offers=${offerIds.join(",")}&adults=${adults}&children=${children}&infants=${infants}`);
      else setHand(h);
    } catch (e: any) { setHandErr(e.message); }
  };
  const openCompare = async () => { setCmp(await api(`/compare?${compare.map((c) => `offer_ids=${c}`).join("&")}`)); };
  if (!legs.length || !legs[0].date) return <div className="container-x py-10">Missing search details. <Link href="/">Start a new search</Link></div>;
  return (
    <div className="container-x space-y-5 py-6">
      <SearchForm compact initial={{ origin: legs[0].origin, destination: legs[0].destination, departure_date: legs[0].date, adults, children, infants, cabin, trip }} />
      {multi && (
        <div className="flex flex-wrap gap-2" role="tablist">{legs.map((l: any, i: number) => (
          <button key={i} role="tab" aria-selected={active === i} onClick={() => setActive(i)} className={`rounded-xl border px-4 py-2 text-sm ${active === i ? "border-brand bg-brand-50 font-semibold" : "border-line bg-white"}`}>
            {trip === "round" ? (i ? "Return" : "Outbound") : `Flight ${i + 1}`}: {l.origin}→{l.destination} {picked[i] ? "✓" : ""}</button>))}</div>)}
      {legs.map((l: any, i: number) => (
        <div key={`${i}${l.origin}${l.destination}${l.date}`} hidden={i !== active}>
          <LegResults leg={l} adults={adults} children={children} infants={infants} cabin={cabin} selectable={multi} selected={picked[i] ?? null}
            onSelect={(id) => { setPicked((p) => ({ ...p, [i]: id })); if (i < legs.length - 1) setActive(i + 1); }} onCompare={toggle} />
        </div>))}
      {multi && (
        <div className="sticky bottom-3 z-30 card flex flex-wrap items-center justify-between gap-3 p-3">
          <span className="text-sm text-mute">{Object.keys(picked).length} of {legs.length} flights selected. Each flight is priced and sold separately by its seller.</span>
          <button className="btn-primary" disabled={!ready} onClick={proceed}>Continue</button>
        </div>)}
      {handErr && <div className="container-x text-sm text-warn">{handErr}</div>}
      {hand && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-ink/50 p-4" onClick={() => setHand(null)}>
          <div className="card glass w-full max-w-lg space-y-4 p-5" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Continue on the seller's site">
            <h2 className="text-xl font-semibold">Continue on the seller&apos;s site</h2>
            <ul className="space-y-2 text-sm">{hand.legs.map((l: any, i: number) => (
              <li key={l.offer_id} className="rounded-xl border border-line p-3">
                <div className="font-medium">{hand.legs.length > 1 ? (i ? "Return" : "Outbound") + ": " : ""}{l.origin} → {l.destination} · {l.departure_date} · {l.flight}</div>
                <div className="text-mute">From ₹{Math.round(l.price / 100).toLocaleString("en-IN")} on {l.seller} <span className="text-xs">(via {l.source})</span></div>
                {!hand.combined_url && l.url && <a className="btn-primary mt-2 inline-block !py-1.5 text-xs text-white no-underline" href={l.url} target="_blank" rel="noopener noreferrer sponsored">Continue on {l.seller} ↗</a>}
              </li>))}</ul>
            {hand.combined_url && <a className="btn-primary w-full text-center text-white no-underline" href={hand.combined_url} target="_blank" rel="noopener noreferrer sponsored">Continue on Aviasales with both dates filled in ↗</a>}
            <p className="text-xs text-mute">{hand.note}</p>
            <button className="btn-ghost w-full" onClick={() => setHand(null)}>Back to results</button>
          </div></div>)}
      {compare.length > 0 && (
        <div className="fixed bottom-4 left-1/2 z-40 flex -translate-x-1/2 items-center gap-3 rounded-2xl bg-navy px-4 py-3 text-sm text-white shadow-card">
          {compare.length} selected for comparison
          <button className="btn !py-1.5 bg-white text-navy" disabled={compare.length < 2} onClick={openCompare}>Compare</button>
          <button className="text-slate-300 underline" onClick={() => setCompare([])}>Clear</button></div>)}
      {cmp && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-ink/50 p-4" onClick={() => setCmp(null)}>
          <div className="card max-h-[90vh] w-full max-w-5xl overflow-auto p-5" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Compare flights">
            <div className="mb-4 flex justify-between"><h2 className="text-xl font-semibold">Compare fares</h2><button className="btn-ghost" onClick={() => setCmp(null)}>Close</button></div>
            <div className="grid gap-4" style={{ gridTemplateColumns: `repeat(${cmp.length}, minmax(220px,1fr))` }}>
              {cmp.map((c) => (
                <div key={c.offer_id} className="rounded-xl border border-line p-3 text-sm">
                  <div className="font-semibold">{c.journey.airline_names.join(" + ")}</div>
                  <div className="text-mute">{c.journey.origin} → {c.journey.destination} · {day(c.journey.departure_local)}</div>
                  <div className="mt-2 flex flex-wrap gap-1"><TrustBadge t={c.selected.trust} /><VerifyBadge s={c.selected.verification_status} /></div>
                  <ul className="my-2 space-y-1 text-xs text-mute"><li>{c.selected.fare.fare_family} · {c.selected.fare.checked_bag_kg} kg checked</li><li>{c.selected.fare.refundable ? "Refundable" : "Non-refundable"}</li><li>Seller: {c.selected.seller_name}</li><li>{c.journey.stops} stop(s)</li></ul>
                  <PriceBreakdown p={c.selected.price} />
                  <Link href={`/flights/${c.offer_id}`} className="btn-primary mt-3 w-full text-white no-underline">View fare</Link>
                </div>))}</div>
          </div></div>)}
    </div>
  );
}
export default function Page() { return <Suspense fallback={<div className="container-x py-10">Loading…</div>}><Inner /></Suspense>; }
