"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { inr, todayPlus, day } from "@/lib/format";
import SeatMap from "@/components/SeatMap";
import { ErrorBox, Field, PriceBreakdown, SimNotice, Spinner } from "@/components/ui";

type Pax = { type: "adult" | "child" | "infant"; first_name: string; middle_name: string; last_name: string; date_of_birth: string; gender: string; nationality: string; passport_number: string; passport_expiry: string; frequent_flyer: string };
const blank = (type: Pax["type"]): Pax => ({ type, first_name: "", middle_name: "", last_name: "", date_of_birth: "", gender: "", nationality: "IN", passport_number: "", passport_expiry: "", frequent_flyer: "" });
const STEPS = ["Passengers", "Seats", "Add-ons", "Review", "Payment"];

function Inner() {
  const sp = useSearchParams(); const router = useRouter(); const { user } = useAuth();
  const offerIds = useMemo(() => (sp.get("offers") || "").split(",").filter(Boolean).map(Number), [sp]);
  const counts = { adult: Number(sp.get("adults") || 1), child: Number(sp.get("children") || 0), infant: Number(sp.get("infants") || 0) };
  const [step, setStep] = useState(0);
  const [details, setDetails] = useState<any[]>([]); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [pax, setPax] = useState<Pax[]>(() => [...Array(counts.adult).fill(0).map(() => blank("adult")), ...Array(counts.child).fill(0).map(() => blank("child")), ...Array(counts.infant).fill(0).map(() => blank("infant"))]);
  const [contact, setContact] = useState({ email: "", phone: "" });
  const [seatMaps, setSeatMaps] = useState<Record<string, any>>({});
  const [seats, setSeats] = useState<Record<string, string>>({}); // `${leg}:${seg}:${pax}` -> seat
  const [seatKey, setSeatKey] = useState<{ leg: number; seg: number; pax: number } | null>(null);
  const [addons, setAddons] = useState<any[]>([]); const [chosenAddons, setChosenAddons] = useState<Record<string, boolean>>({});
  const [coupon, setCoupon] = useState(""); const [couponRes, setCouponRes] = useState<any>(null);
  const [gst, setGst] = useState({ on: false, gstin: "", company_name: "", address: "" });
  const [terms, setTerms] = useState(false);
  const [booking, setBooking] = useState<any>(null);
  const [method, setMethod] = useState("upi");
  const [idem] = useState(() => `bk-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  const [saved, setSaved] = useState<any[]>([]);

  useEffect(() => { Promise.all(offerIds.map((id) => api(`/offers/${id}`))).then(setDetails).catch((e) => setErr(e.message)); api("/addons").then((r) => setAddons(r.addons)).catch(() => {}); }, [offerIds]);
  useEffect(() => { if (user) { setContact((c) => ({ ...c, email: c.email || user.email, phone: c.phone || user.phone || "" })); api("/me/passengers").then(setSaved).catch(() => {}); } }, [user]);

  const fareTotal = details.reduce((a, d) => a + d.selected.price.total, 0);
  const seatsTotal = useMemo(() => Object.entries(seats).reduce((a, [k, s]) => { const [l, g] = k.split(":"); const m = seatMaps[`${l}:${g}`]; return a + (m?.seats.find((x: any) => x.seat === s)?.price || 0); }, 0), [seats, seatMaps]);
  const addonsTotal = useMemo(() => Object.keys(chosenAddons).filter((k) => chosenAddons[k]).reduce((a, k) => { const [code, p] = k.split("|"); const ad = addons.find((x) => x.code === code); return a + (ad ? ad.price : 0); }, 0), [chosenAddons, addons]);
  const discount = couponRes?.discount || 0;
  const grand = fareTotal + seatsTotal + addonsTotal - discount;

  const upd = (i: number, k: keyof Pax, v: string) => setPax((p) => p.map((x, j) => j === i ? { ...x, [k]: v } : x));
  const validatePax = () => {
    for (const [i, p] of pax.entries()) {
      if (!p.first_name.trim() || !p.last_name.trim()) return `Passenger ${i + 1}: enter first and last name as on the travel document`;
      if (!/^[A-Za-z .'-]+$/.test(p.first_name + p.last_name)) return `Passenger ${i + 1}: names must use letters only`;
      if (!p.date_of_birth) return `Passenger ${i + 1}: date of birth is required`;
      const age = (Date.now() - new Date(p.date_of_birth).getTime()) / 3.156e10;
      if (p.type === "adult" && age < 12) return `Passenger ${i + 1}: adults must be 12 or older`;
      if (p.type === "child" && (age < 2 || age >= 12)) return `Passenger ${i + 1}: children must be 2 to 11 years old`;
      if (p.type === "infant" && age >= 2) return `Passenger ${i + 1}: infants must be under 2`;
    }
    if (!/^\S+@\S+\.\S+$/.test(contact.email)) return "Enter a valid contact email";
    if (!/^\+?\d{10,14}$/.test(contact.phone)) return "Enter a phone number with 10 to 14 digits";
    return "";
  };
  const loadSeatMap = async (leg: number, seg: number) => {
    const k = `${leg}:${seg}`; if (seatMaps[k]) return;
    try { const m = await api(`/offers/${offerIds[leg]}/seatmap?segment=${seg}`); setSeatMaps((s) => ({ ...s, [k]: m })); } catch (e: any) { setErr(e.message); }
  };
  const next = async () => {
    setErr("");
    if (step === 0) { const e = validatePax(); if (e) return setErr(e); }
    if (step === 3 && !terms) return setErr("Please accept the terms to continue");
    if (step === 3) return createBooking();
    setStep(step + 1);
  };
  const applyCoupon = async () => {
    setErr(""); try { setCouponRes(await api("/coupons/validate", { body: { code: coupon, offer_ids: offerIds } })); } catch (e: any) { setCouponRes(null); setErr(e.message); }
  };
  const createBooking = async () => {
    setBusy(true);
    try {
      const body: any = {
        offer_ids: offerIds, contact_email: contact.email, contact_phone: contact.phone, accept_terms: true, expected_total: fareTotal, idempotency_key: idem,
        passengers: pax.map((p) => ({ type: p.type, first_name: p.first_name, middle_name: p.middle_name || undefined, last_name: p.last_name, date_of_birth: p.date_of_birth, gender: p.gender || undefined, nationality: p.nationality || undefined, passport_number: p.passport_number || undefined, passport_expiry: p.passport_expiry || undefined, frequent_flyer: p.frequent_flyer || undefined })),
        seats: Object.entries(seats).map(([k, s]) => { const [l, g, pi] = k.split(":").map(Number); return { leg_index: l, segment_position: g, passenger_index: pi, seat: s }; }),
        addons: Object.keys(chosenAddons).filter((k) => chosenAddons[k]).map((k) => { const [code, p] = k.split("|"); return { code, passenger_index: p === "" ? undefined : Number(p) }; }),
        coupon_code: couponRes ? couponRes.code : undefined,
        gst: gst.on ? { gstin: gst.gstin, company_name: gst.company_name, address: gst.address } : undefined,
      };
      setBooking(await api("/bookings", { body })); setStep(4);
    } catch (e: any) {
      setErr(e.status === 409 ? `${e.message} Please go back to the results or re-check the price.` : e.message);
    }
    setBusy(false);
  };
  const pay = async () => {
    setBusy(true); setErr("");
    try {
      const p = await api("/payments/initiate", { body: { booking_reference: booking.reference, method, idempotency_key: `pay-${idem}` } });
      router.push(`/booking/${booking.reference}?pay=${p.payment_id}${user ? "" : `&email=${encodeURIComponent(contact.email)}`}`);
    } catch (e: any) { setErr(e.message); setBusy(false); }
  };

  if (!offerIds.length) return <div className="container-x py-10">No flight selected.</div>;
  if (!details.length && !err) return <div className="container-x py-10"><Spinner /></div>;
  return (
    <div className="container-x grid gap-6 py-8 lg:grid-cols-[1fr_340px]">
      <div className="space-y-5">
        <ol className="flex flex-wrap gap-2 text-xs" aria-label="Progress">{STEPS.map((s, i) => <li key={s} className={`rounded-full px-3 py-1 ${i === step ? "bg-brand text-white" : i < step ? "bg-ok-50 text-ok" : "bg-white text-mute border border-line"}`}>{i + 1}. {s}</li>)}</ol>
        {details[0]?.selected.is_simulated && <SimNotice>Demonstration booking: no real ticket is issued and no real money moves.</SimNotice>}
        {err && <ErrorBox msg={err} />}

        {step === 0 && (<div className="space-y-4">
          {pax.map((p, i) => (
            <section key={i} className="card space-y-3 p-5"><div className="flex items-center justify-between"><h2 className="font-semibold">Passenger {i + 1} · <span className="capitalize">{p.type}</span></h2>
              {saved.length > 0 && <select className="input !w-auto text-xs" onChange={(e) => { const s = saved.find((x) => String(x.id) === e.target.value); if (s) setPax((q) => q.map((x, j) => j === i ? { ...x, first_name: s.first_name, middle_name: s.middle_name || "", last_name: s.last_name, date_of_birth: s.date_of_birth, gender: s.gender || "", nationality: s.nationality || "IN", frequent_flyer: s.frequent_flyer || "" } : x)); }} defaultValue=""><option value="">Use saved passenger</option>{saved.map((s) => <option key={s.id} value={s.id}>{s.first_name} {s.last_name}</option>)}</select>}</div>
              <div className="grid gap-3 sm:grid-cols-3"><Field label="First name"><input className="input" value={p.first_name} onChange={(e) => upd(i, "first_name", e.target.value)} autoComplete="given-name" /></Field>
                <Field label="Middle name (optional)"><input className="input" value={p.middle_name} onChange={(e) => upd(i, "middle_name", e.target.value)} /></Field>
                <Field label="Last name"><input className="input" value={p.last_name} onChange={(e) => upd(i, "last_name", e.target.value)} autoComplete="family-name" /></Field></div>
              <div className="grid gap-3 sm:grid-cols-3"><Field label="Date of birth"><input type="date" className="input" max={todayPlus(0)} value={p.date_of_birth} onChange={(e) => upd(i, "date_of_birth", e.target.value)} /></Field>
                <Field label="Gender"><select className="input" value={p.gender} onChange={(e) => upd(i, "gender", e.target.value)}><option value="">Select</option><option value="male">Male</option><option value="female">Female</option><option value="other">Other</option></select></Field>
                <Field label="Frequent flyer no. (optional)"><input className="input" value={p.frequent_flyer} onChange={(e) => upd(i, "frequent_flyer", e.target.value)} /></Field></div>
              <details className="text-sm"><summary className="cursor-pointer text-brand">Passport details (required for international travel)</summary>
                <div className="mt-3 grid gap-3 sm:grid-cols-3"><Field label="Nationality (2-letter)"><input className="input" maxLength={2} value={p.nationality} onChange={(e) => upd(i, "nationality", e.target.value.toUpperCase())} /></Field>
                  <Field label="Passport number"><input className="input" value={p.passport_number} onChange={(e) => upd(i, "passport_number", e.target.value)} autoComplete="off" /></Field>
                  <Field label="Passport expiry"><input type="date" className="input" min={todayPlus(0)} value={p.passport_expiry} onChange={(e) => upd(i, "passport_expiry", e.target.value)} /></Field></div>
                <p className="mt-2 text-xs text-mute">Passport numbers are encrypted at rest and shared only with the seller you book with.</p></details>
            </section>))}
          <section className="card grid gap-3 p-5 sm:grid-cols-2"><h2 className="font-semibold sm:col-span-2">Contact details</h2>
            <Field label="Email"><input type="email" className="input" value={contact.email} onChange={(e) => setContact({ ...contact, email: e.target.value })} autoComplete="email" /></Field>
            <Field label="Mobile (with country code)"><input className="input" placeholder="+919876543210" value={contact.phone} onChange={(e) => setContact({ ...contact, phone: e.target.value })} autoComplete="tel" /></Field>
            <p className="text-xs text-mute sm:col-span-2">Your e-ticket and updates go here. Names must match your travel documents exactly.</p></section>
        </div>)}

        {step === 1 && (<section className="card space-y-4 p-5">
          <h2 className="font-semibold">Choose seats (optional)</h2>
          {details.map((d, leg) => d.journey.segments.map((s: any, seg: number) => (
            <div key={`${leg}${seg}`} className="rounded-xl border border-line p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><b>{s.flight_number} · {s.origin} → {s.destination}</b>
                <button className="btn-ghost !py-1 text-xs" onClick={() => { loadSeatMap(leg, seg); setSeatKey({ leg, seg, pax: seatKey?.leg === leg && seatKey.seg === seg ? seatKey.pax : 0 }); }}>Open seat map</button></div>
              <div className="flex flex-wrap gap-2 text-xs">{pax.map((p, pi) => <button key={pi} className={`rounded-full border px-3 py-1 ${seatKey?.leg === leg && seatKey.seg === seg && seatKey.pax === pi ? "border-brand bg-brand-50" : "border-line"}`} disabled={p.type === "infant"}
                onClick={() => { loadSeatMap(leg, seg); setSeatKey({ leg, seg, pax: pi }); }}>{p.first_name || `Passenger ${pi + 1}`}: {p.type === "infant" ? "lap infant" : seats[`${leg}:${seg}:${pi}`] || "no seat"}</button>)}</div>
              {seatKey?.leg === leg && seatKey.seg === seg && seatMaps[`${leg}:${seg}`] && (
                <div className="mt-3"><SeatMap map={seatMaps[`${leg}:${seg}`]} mine={seats[`${leg}:${seg}:${seatKey.pax}`]}
                  chosen={Object.fromEntries(Object.entries(seats).filter(([k]) => k.startsWith(`${leg}:${seg}:`)).map(([, v]) => [v, 1]))}
                  onPick={(seat) => setSeats((x) => ({ ...x, [`${leg}:${seg}:${seatKey.pax}`]: seat }))} /></div>)}
            </div>)))}
          <p className="text-xs text-mute">A seat is held for 15 minutes while you complete payment. If payment is not made it is released.</p>
        </section>)}

        {step === 2 && (<section className="card space-y-4 p-5"><h2 className="font-semibold">Add-ons (optional)</h2>
          <p className="text-xs text-mute">Add-ons are confirmed only when the airline or seller confirms them. Partner add-ons here are simulated.</p>
          {Object.entries(addons.reduce((g: any, a) => { (g[a.category] ||= []).push(a); return g; }, {})).map(([cat, list]: any) => (
            <div key={cat}><div className="label capitalize">{cat.replace("_", " ")}</div>
              <ul className="space-y-1">{list.map((a: any) => (
                <li key={a.code} className="rounded-lg border border-line p-2 text-sm">
                  <div className="flex justify-between"><span>{a.label}{!a.refundable && <span className="ml-2 text-xs text-mute">non-refundable</span>}</span><b>{a.price ? inr(a.price) : "Free"}{a.per_passenger ? " each" : ""}</b></div>
                  <div className="mt-1 flex flex-wrap gap-3">{(a.per_passenger ? pax.map((_, i) => String(i)) : [""]).map((pi) => { const k = `${a.code}|${pi}`; return (
                    <label key={k} className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!chosenAddons[k]} onChange={(e) => setChosenAddons({ ...chosenAddons, [k]: e.target.checked })} />{pi === "" ? "Add" : pax[Number(pi)].first_name || `Passenger ${Number(pi) + 1}`}</label>); })}</div></li>))}</ul></div>))}
        </section>)}

        {step === 3 && (<div className="space-y-4">
          <section className="card space-y-3 p-5"><h2 className="font-semibold">Review</h2>
            {details.map((d) => <div key={d.offer_id} className="rounded-xl bg-mist p-3 text-sm"><b>{d.journey.origin} → {d.journey.destination}</b> · {day(d.journey.departure_local)} · sold by <b>{d.selected.seller_name}</b> · {d.selected.fare.fare_family}<div className="text-xs text-mute">{d.selected.fare.refundable ? "Refundable fare" : "Non-refundable fare"}. The seller issues the ticket.</div></div>)}
            <div className="grid gap-2 text-sm sm:grid-cols-2">{pax.map((p, i) => <div key={i}>{i + 1}. {p.first_name} {p.last_name} <span className="text-mute">({p.type})</span></div>)}</div></section>
          <section className="card space-y-3 p-5"><h2 className="font-semibold">Coupon</h2>
            <div className="flex gap-2"><input className="input" placeholder="Enter code (e.g. WELCOME5)" value={coupon} onChange={(e) => setCoupon(e.target.value.toUpperCase())} /><button className="btn-ghost" onClick={applyCoupon}>Apply</button></div>
            {couponRes && <p className="text-sm text-ok">{couponRes.description}. You save {inr(couponRes.discount)}.</p>}</section>
          <section className="card space-y-3 p-5"><label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={gst.on} onChange={(e) => setGst({ ...gst, on: e.target.checked })} />I need a GST invoice</label>
            {gst.on && <div className="grid gap-3 sm:grid-cols-2"><Field label="GSTIN"><input className="input" value={gst.gstin} onChange={(e) => setGst({ ...gst, gstin: e.target.value.toUpperCase() })} /></Field><Field label="Company name"><input className="input" value={gst.company_name} onChange={(e) => setGst({ ...gst, company_name: e.target.value })} /></Field><div className="sm:col-span-2"><Field label="Address"><input className="input" value={gst.address} onChange={(e) => setGst({ ...gst, address: e.target.value })} /></Field></div></div>}</section>
          <label className="card flex items-start gap-3 p-4 text-sm"><input type="checkbox" className="mt-1" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
            <span>I have checked the passenger names, the fare rules and the seller&apos;s cancellation terms, and I accept the <a href="/legal/terms" target="_blank">terms</a> and <a href="/legal/refunds" target="_blank">refund policy</a>.</span></label>
        </div>)}

        {step === 4 && booking && (<section className="card space-y-4 p-5">
          <h2 className="font-semibold">Payment</h2>
          <p className="text-sm text-mute">Booking <b>{booking.reference}</b> is held until {new Date(booking.hold_expires_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}. It is confirmed only after the payment provider confirms your payment.</p>
          <div className="grid gap-2 sm:grid-cols-2">{[["upi", "UPI"], ["card", "Credit / debit card"], ["netbanking", "Net banking"], ["wallet", "Wallet"]].map(([k, l]) => (
            <label key={k} className={`flex cursor-pointer items-center gap-2 rounded-xl border p-3 text-sm ${method === k ? "border-brand bg-brand-50" : "border-line"}`}><input type="radio" name="m" checked={method === k} onChange={() => setMethod(k)} />{l}</label>))}</div>
          <p className="text-xs text-mute">Payments run in simulated mode: you will choose a success or failure outcome on the next screen. No real money moves.</p>
          <button className="btn-primary w-full" disabled={busy} onClick={pay}>{busy ? "Starting payment…" : `Pay ${inr(booking.totals.grand_total)}`}</button></section>)}

        {step < 4 && <div className="flex justify-between">
          <button className="btn-ghost" disabled={step === 0} onClick={() => { setErr(""); setStep(step - 1); }}>Back</button>
          <button className="btn-primary" disabled={busy} onClick={next}>{step === 3 ? (busy ? "Creating booking…" : "Confirm and continue to payment") : "Continue"}</button></div>}
      </div>
      <aside className="card h-fit space-y-3 p-5 lg:sticky lg:top-24">
        <h2 className="font-semibold">Price summary</h2>
        {details.map((d, i) => <PriceBreakdown key={i} p={d.selected.price} />)}
        <dl className="space-y-1 border-t border-line pt-2 text-sm">
          {seatsTotal > 0 && <div className="flex justify-between"><dt className="text-mute">Seats</dt><dd>{inr(seatsTotal)}</dd></div>}
          {addonsTotal > 0 && <div className="flex justify-between"><dt className="text-mute">Add-ons</dt><dd>{inr(addonsTotal)}</dd></div>}
          {discount > 0 && <div className="flex justify-between text-ok"><dt>Coupon</dt><dd>−{inr(discount)}</dd></div>}
          <div className="flex justify-between text-base font-semibold"><dt>You pay</dt><dd>{inr(booking ? booking.totals.grand_total : grand)}</dd></div></dl>
        <p className="text-xs text-mute">FareFair adds no fee. Seller: {details[0]?.selected.seller_name}.</p>
      </aside>
    </div>
  );
}
export default function Page() { return <Suspense fallback={null}><Inner /></Suspense>; }
