"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { inr, todayPlus } from "@/lib/format";
import AirportInput from "@/components/AirportInput";
import { Chip, Empty, ErrorBox, Field } from "@/components/ui";

function WhatsAppBox({ wa, reload }: { wa: any; reload: () => void }) {
  const [num, setNum] = useState("+91"); const [consent, setConsent] = useState(false); const [code, setCode] = useState(""); const [stage, setStage] = useState<"form" | "code">("form"); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const start = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); setMsg(""); try { const d = await api("/me/whatsapp", { body: { number: num.replace(/\s/g, ""), consent } }); setStage("code"); setMsg(d.dev_code ? `Development mode: your code is ${d.dev_code}` : "We sent a 6-digit code to your WhatsApp."); } catch (x: any) { setErr(x.message); } };
  const verify = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); try { await api("/me/whatsapp/verify", { body: { code } }); setStage("form"); setCode(""); reload(); } catch (x: any) { setErr(x.message); } };
  if (!wa) return null;
  if (wa.connected) return (<div className="glass rounded-3xl p-5"><div className="flex items-center justify-between gap-3"><div><div className="font-semibold">WhatsApp alerts are on</div><div className="text-sm text-mute">Sending to ••••{wa.number_last4}</div></div>
    <button className="btn-ghost text-xs" onClick={async () => { await api("/me/whatsapp", { method: "DELETE" }); reload(); }}>Turn off</button></div></div>);
  return (<div className="glass spot spot-glass rounded-3xl p-5"><div className="mb-1 flex items-center gap-2 font-semibold"><span className="grid h-7 w-7 place-items-center rounded-full bg-ok text-white">✆</span>Get alerts on WhatsApp</div>
    <p className="mb-3 text-sm text-mute">We message you only when a fare reaches your target. No promotions. Turn it off any time.</p>
    {stage === "form" ? (<form onSubmit={start} className="space-y-3"><Field label="WhatsApp number"><input className="input" value={num} onChange={(e) => setNum(e.target.value)} placeholder="+919876543210" required /></Field>
      <label className="flex items-start gap-2 text-xs text-mute"><input type="checkbox" className="mt-0.5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />I agree to receive FareFair price alerts on WhatsApp at this number.</label>
      {err && <ErrorBox msg={err} />}<button className="btn-primary w-full" disabled={!consent}>Send verification code</button></form>)
    : (<form onSubmit={verify} className="space-y-3"><Field label="6-digit code"><input className="input" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required /></Field>
      {msg && <p role="status" className="rounded-xl bg-ok-50 p-3 text-sm text-ok">{msg}</p>}{err && <ErrorBox msg={err} />}<div className="flex gap-2"><button className="btn-primary flex-1">Verify</button><button type="button" className="btn-ghost" onClick={() => setStage("form")}>Change number</button></div></form>)}
  </div>);
}

export default function Alerts() {
  const { user, ready } = useAuth();
  const [list, setList] = useState<any[]>([]); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [f, setF] = useState({ origin: "AMD", destination: "DEL", date: todayPlus(30), target: 3000, adults: 1, email: true, sms: false, wa: false });
  const [wa, setWa] = useState<any>(null);
  const loadWa = () => api("/me/whatsapp").then(setWa).catch(() => {});
  const load = () => api("/me/alerts").then(setList).catch((e) => setErr(e.message));
  useEffect(() => { if (user) { load(); loadWa(); } }, [user]);
  if (ready && !user) return <div className="container-x max-w-xl py-12"><Empty title="Sign in to set price alerts" body="We check fares for you and tell you when the lowest total reaches your target." action={<Link href="/login" className="btn-primary text-white no-underline">Sign in</Link>} /></div>;
  const create = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); setBusy(true); try { await api("/me/alerts", { body: { origin: f.origin, destination: f.destination, departure_date: f.date, adults: f.adults, target_price: Math.round(f.target * 100), notify_email: f.email, notify_sms: f.sms, notify_whatsapp: f.wa && !!wa?.connected } }); await load(); } catch (x: any) { setErr(x.message); } setBusy(false); };
  return (
    <div className="container-x grid gap-6 py-8 lg:grid-cols-[360px_1fr]">
      <div className="space-y-4"><WhatsAppBox wa={wa} reload={loadWa} />
      <form onSubmit={create} className="card h-fit space-y-3 p-5"><h1 className="text-xl font-semibold">New price alert</h1>
        <AirportInput id="ao" label="From" value={f.origin} onChange={(v) => setF({ ...f, origin: v })} /><AirportInput id="ad" label="To" value={f.destination} onChange={(v) => setF({ ...f, destination: v })} />
        <Field label="Travel date"><input type="date" className="input" min={todayPlus(0)} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
        <Field label="Alert me at or below (₹, total)"><input type="number" min={500} className="input" value={f.target} onChange={(e) => setF({ ...f, target: Number(e.target.value) })} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.email} onChange={(e) => setF({ ...f, email: e.target.checked })} />Email me</label>
        <label className={`flex items-center gap-2 text-sm ${wa?.connected ? "" : "opacity-50"}`}><input type="checkbox" disabled={!wa?.connected} checked={f.wa && !!wa?.connected} onChange={(e) => setF({ ...f, wa: e.target.checked })} />WhatsApp me {wa?.connected ? `(••••${wa.number_last4})` : "(connect WhatsApp first)"}</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.sms} onChange={(e) => setF({ ...f, sms: e.target.checked })} />SMS (needs a mobile number on your account)</label>
        {err && <ErrorBox msg={err} />}<button className="btn-primary w-full" disabled={busy}>{busy ? "Checking fares…" : "Create alert"}</button></form></div>
      <section className="space-y-3"><div className="flex items-center justify-between"><h2 className="text-xl font-semibold">Your alerts</h2><button className="btn-ghost text-xs" onClick={async () => { await api("/me/alerts/check", { method: "POST" }); load(); }}>Check now</button></div>
        {list.length === 0 && <Empty title="No alerts yet" />}
        {list.map((a) => (<div key={a.id} className="card flex flex-wrap items-center justify-between gap-3 p-4"><div><b>{a.origin} → {a.destination}</b> · {a.departure_date}<div className="text-sm text-mute">Target {inr(a.target_price)} · now {a.last_price ? inr(a.last_price) : "no fares found"}</div></div>
          <div className="flex items-center gap-2"><Chip tone={a.status === "below_target" ? "ok" : a.status === "above_target" ? "warn" : "mute"}>{a.status === "below_target" ? "Target reached" : a.status === "above_target" ? "Above target" : "No data"}</Chip><button className="text-sm text-bad" onClick={async () => { await api(`/me/alerts/${a.id}`, { method: "DELETE" }); load(); }}>Delete</button></div></div>))}
        <p className="text-xs text-mute">Alerts are checked on a schedule and when you press “Check now”. Prices can change before you book; an alert is not a price guarantee. Demo suppliers produce simulated prices.</p></section>
    </div>
  );
}
