"use client";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { clock, day, dur, inr } from "@/lib/format";
import { Chip, ErrorBox, SimNotice, Spinner } from "@/components/ui";

function Inner() {
  const { ref } = useParams<{ ref: string }>(); const sp = useSearchParams();
  const email = sp.get("email"); const payId = sp.get("pay");
  const q = email ? `?email=${encodeURIComponent(email)}` : "";
  const [b, setB] = useState<any>(null); const [err, setErr] = useState(""); const [quote, setQuote] = useState<any>(null);
  const [busy, setBusy] = useState(false); const [note, setNote] = useState(""); const [reason, setReason] = useState(""); const [inv, setInv] = useState<any>(null);
  const load = useCallback(async () => { try { setB(await api(`/bookings/${ref}${q}`)); setErr(""); } catch (e: any) { setErr(e.message); } }, [ref, q]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (b?.status === "pending" && b.payment_status === "pending") { const t = setInterval(load, 3000); return () => clearInterval(t); } }, [b, load]);
  const simulate = async (outcome: string) => { setBusy(true); try { await api(`/payments/${payId || b.payments[b.payments.length - 1].id}/simulate?outcome=${outcome}`, { method: "POST" }); await load(); } catch (e: any) { setErr(e.message); } setBusy(false); };
  const getQuote = async () => { try { setQuote(await api(`/bookings/${ref}/cancellation-quote${q}`)); } catch (e: any) { setErr(e.message); } };
  const cancel = async () => { setBusy(true); try { const r = await api(`/bookings/${ref}/cancel${q}`, { method: "POST" }); setB(r); setQuote(null); setNote(r.refund ? `Cancelled. Refund of ${inr(r.refund.amount)} is ${r.refund.status}. Timing depends on your bank.` : "Cancelled."); } catch (e: any) { setErr(e.message); } setBusy(false); };
  const change = async () => { try { const r = await api(`/bookings/${ref}/change-request`, { body: { reason, email: email || undefined } }); setNote(r.note); } catch (e: any) { setErr(e.message); } };
  const invoice = async () => { try { setInv(await api(`/bookings/${ref}/invoice${q}`)); } catch (e: any) { setErr(e.message); } };
  if (err && !b) return <div className="container-x py-10"><ErrorBox msg={err} /></div>;
  if (!b) return <div className="container-x py-10"><Spinner /></div>;
  const tone = b.status === "ticketed" ? "ok" : b.status === "pending" ? "warn" : "bad";
  const needsPay = b.status === "pending" && ["initiated", "pending", "failed"].includes(b.payment_status);
  return (
    <div className="container-x max-w-3xl space-y-5 py-8">
      {b.is_simulated && <SimNotice>{b.notice}</SimNotice>}
      <section className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><div className="text-xs text-mute">Booking reference</div><h1 className="font-display text-3xl font-bold tracking-wider">{b.reference}</h1></div>
          <div className="text-right"><Chip tone={tone}>{b.status}</Chip><div className="mt-1 text-xs text-mute">Payment: {b.payment_status}</div>{b.pnr && <div className="mt-1 text-sm">PNR <b>{b.pnr}</b></div>}</div></div>
        {b.status === "pending" && <p className="mt-3 text-sm text-warn">Not confirmed yet. Seats are held until {b.hold_expires_at ? new Date(b.hold_expires_at).toLocaleTimeString("en-IN") : "—"} and the booking is confirmed only after payment succeeds.</p>}
        {b.status === "ticketed" && <p className="mt-3 text-sm text-ok">Ticket issued. Check in with the airline before the check-in deadline and carry valid ID.</p>}
      </section>
      {err && <ErrorBox msg={err} />}{note && <p role="status" className="rounded-xl bg-ok-50 p-3 text-sm text-ok">{note}</p>}
      {needsPay && (
        <section className="card space-y-3 p-5"><h2 className="font-semibold">Simulated payment gateway</h2>
          <p className="text-sm text-mute">Choose an outcome. The result is delivered as a signed webhook, exactly as a real gateway would.</p>
          <div className="flex gap-2"><button className="btn-ok" disabled={busy} onClick={() => simulate("success")}>Pay successfully</button><button className="btn-ghost" disabled={busy} onClick={() => simulate("failure")}>Fail payment</button></div>
          {b.payments.some((p: any) => p.status === "failed") && <p className="text-sm text-bad">Last attempt failed: {b.payments.find((p: any) => p.status === "failed").failure_reason || "declined"}. You can try again from the booking page.</p>}</section>)}
      {b.items.map((it: any) => (
        <section key={it.leg_index} className="card p-5">
          <h2 className="font-semibold">{it.journey.origin} → {it.journey.destination} · {day(it.journey.departure_local || it.journey.departure_utc)}</h2>
          {it.journey.segments?.map((s: any, i: number) => <div key={i} className="mt-2 text-sm"><b>{clock(s.departure_local)}</b> {s.origin} → <b>{clock(s.arrival_local)}</b> {s.destination} · {s.airline_name} {s.flight_number} · {dur(s.duration_minutes)}</div>)}
          <p className="mt-2 text-xs text-mute">{it.fare.fare_family} fare · sold by {it.fare.seller} · {inr(it.price)}</p></section>))}
      <section className="card p-5"><h2 className="mb-2 font-semibold">Passengers</h2>
        <ul className="space-y-1 text-sm">{b.passengers.map((p: any) => <li key={p.id}>{p.first_name} {p.last_name} <span className="text-mute">· {p.type}{p.passport_last4 ? ` · passport …${p.passport_last4}` : ""} {b.seats.filter((s: any) => s.passenger_id === p.id).map((s: any) => `· seat ${s.seat}`).join(" ")}</span></li>)}</ul></section>
      <section className="card p-5 text-sm"><h2 className="mb-2 font-semibold">Totals</h2>
        {[["Fares", b.totals.fare], ["Seats", b.totals.seats], ["Add-ons", b.totals.addons]].map(([l, v]: any) => v > 0 && <div key={l} className="flex justify-between"><span className="text-mute">{l}</span>{inr(v)}</div>)}
        {b.totals.discount > 0 && <div className="flex justify-between text-ok"><span>Discount {b.coupon_code}</span>−{inr(b.totals.discount)}</div>}
        <div className="flex justify-between"><span className="text-mute">FareFair fee</span><span className="text-ok">₹0</span></div>
        <div className="mt-1 flex justify-between border-t border-line pt-1 font-semibold"><span>Total</span>{inr(b.totals.grand_total)}</div></section>
      {b.refunds.length > 0 && <section className="card p-5 text-sm"><h2 className="mb-2 font-semibold">Refunds</h2>{b.refunds.map((r: any) => <div key={r.id} className="flex justify-between"><span>{inr(r.amount)} <span className="text-mute">(fee {inr(r.cancellation_fee)})</span></span><Chip tone={r.status === "completed" ? "ok" : "warn"}>{r.status}</Chip></div>)}</section>}
      {b.can_cancel && (
        <section className="card space-y-3 p-5"><h2 className="font-semibold">Manage booking</h2>
          <div className="flex flex-wrap gap-2">
            {b.status === "ticketed" && <><a className="btn-ghost no-underline" href="#" onClick={(e) => { e.preventDefault(); window.print(); }}>Print e-ticket</a><button className="btn-ghost" onClick={invoice}>View invoice</button></>}
            <button className="btn-ghost" onClick={getQuote}>See cancellation refund</button></div>
          {quote && (<div className="rounded-xl bg-mist p-3 text-sm">
            <div className="font-semibold">Estimated refund: {inr(quote.total_refund)}</div>
            <ul className="mt-1 space-y-0.5 text-xs text-mute">{quote.lines?.map((l: any, i: number) => <li key={i}>{l.label}: {inr(l.amount)}</li>)}</ul>
            {quote.note && <p className="mt-1 text-xs text-mute">{quote.note}</p>}
            <button className="btn mt-3 bg-bad text-white" disabled={busy} onClick={cancel}>Confirm cancellation</button></div>)}
          {b.status === "ticketed" && <div className="space-y-2"><label className="label" htmlFor="reason">Request a change</label><textarea id="reason" className="input" rows={2} placeholder="What would you like to change?" value={reason} onChange={(e) => setReason(e.target.value)} /><button className="btn-ghost" disabled={reason.length < 5} onClick={change}>Send change request</button></div>}
        </section>)}
      {inv && <section className="card space-y-1 p-5 text-sm"><h2 className="font-semibold">Invoice {inv.invoice_number}</h2>{inv.lines.map((l: any, i: number) => <div key={i} className="flex justify-between"><span>{l.description}</span><span>{inr(l.base + l.taxes + l.fees)}</span></div>)}<div className="flex justify-between font-semibold"><span>Total</span><span>{inr(inv.total)}</span></div><p className="text-xs text-mute">{inv.seller_notice}</p></section>}
    </div>
  );
}
export default function Page() { return <Suspense fallback={null}><Inner /></Suspense>; }
