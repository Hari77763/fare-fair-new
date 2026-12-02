"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { inr, todayPlus } from "@/lib/format";
import AirportInput from "@/components/AirportInput";
import { ErrorBox, Spinner } from "@/components/ui";

const W = 800, H = 460, LON0 = 30, LON1 = 150, LAT0 = -10, LAT1 = 60;
const xy = (lat: number, lon: number) => [((lon - LON0) / (LON1 - LON0)) * W, H - ((lat - LAT0) / (LAT1 - LAT0)) * H];

export default function Explore() {
  const [origin, setOrigin] = useState("AMD"); const [tag, setTag] = useState(""); const [d, setD] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false); const [hover, setHover] = useState<any>(null);
  const [plan, setPlan] = useState("beach trip under 8000 in December"); const [pr, setPr] = useState<any>(null); const [pb, setPb] = useState(false);
  useEffect(() => { setBusy(true); setErr(""); api(`/insights/explore?origin=${origin}${tag ? `&tag=${tag}` : ""}&departure_date=${todayPlus(21)}`).then(setD).catch((e) => setErr(e.message)).finally(() => setBusy(false)); }, [origin, tag]);
  const runPlan = async (e: React.FormEvent) => { e.preventDefault(); setPb(true); setErr(""); try { setPr(await api("/insights/plan", { body: { text: plan, origin } })); } catch (x: any) { setErr(x.message); } setPb(false); };
  return (
    <div className="container-x space-y-6 py-8"><h1 className="text-3xl font-semibold">Explore</h1>
      <div className="card grid items-end gap-3 p-4 md:grid-cols-[260px_1fr]"><AirportInput id="eo" label="Flying from" value={origin} onChange={setOrigin} />
        <div className="flex flex-wrap gap-2">{["", "beach", "mountains", "culture", "city", "nature", "shopping"].map((t) => <button key={t} onClick={() => setTag(t)} className={`rounded-full px-3 py-1.5 text-sm ${tag === t ? "bg-brand text-white" : "bg-mist text-mute"}`}>{t || "Anywhere"}</button>)}</div></div>
      {err && <ErrorBox msg={err} />}{busy && <Spinner label="Finding fares" />}
      {d && (<div className="grid gap-5 lg:grid-cols-[1fr_320px]">
        <div className="card overflow-hidden p-2"><svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Map of destinations with lowest fares"><rect width={W} height={H} fill="#EEF4FF" />
          {[0, 1, 2, 3, 4, 5].map((i) => <line key={i} x1={0} x2={W} y1={(H / 5) * i} y2={(H / 5) * i} stroke="#DCE8FF" />)}
          {d.destinations.map((x: any) => { const [ox, oy] = xy(d.origin.lat, d.origin.lon); const [px, py] = xy(x.lat, x.lon); return <line key={`l${x.iata}`} x1={ox} y1={oy} x2={px} y2={py} stroke="#1D5FD1" strokeOpacity={hover?.iata === x.iata ? 0.7 : 0.12} />; })}
          {d.destinations.map((x: any) => { const [px, py] = xy(x.lat, x.lon); return (
            <g key={x.iata} onMouseEnter={() => setHover(x)} onMouseLeave={() => setHover(null)} tabIndex={0} onFocus={() => setHover(x)}>
              <circle cx={px} cy={py} r={hover?.iata === x.iata ? 9 : 6} fill={x.domestic ? "#1D5FD1" : "#0E9F6E"} /><text x={px + 9} y={py + 4} fontSize="11" fill="#0B1B33">{x.iata} {inr(x.lowest_price)}</text></g>); })}
          {(() => { const [ox, oy] = xy(d.origin.lat, d.origin.lon); return <g><circle cx={ox} cy={oy} r={8} fill="#0F2A4D" /><text x={ox + 10} y={oy - 8} fontSize="12" fontWeight="600">{d.origin.iata}</text></g>; })()}</svg>
          <div className="flex gap-4 px-3 pb-2 text-xs text-mute"><span><i className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-brand" />Domestic</span><span><i className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-ok" />International</span></div></div>
        <ul className="card max-h-[520px] divide-y divide-line overflow-auto">{d.destinations.map((x: any) => <li key={x.iata}><Link href={`/search?origin=${d.origin.iata}&destination=${x.iata}&date=${d.departure_date}&adults=1`} className="flex items-center justify-between px-4 py-3 text-ink no-underline hover:bg-mist"><span><b>{x.city}</b><span className="block text-xs text-mute">{x.tags.join(" · ")}</span></span><b>{inr(x.lowest_price)}</b></Link></li>)}</ul></div>)}
      {d && <p className="text-xs text-mute">{d.note}</p>}
      <section className="card space-y-3 p-5"><h2 className="font-semibold">Trip planner</h2><p className="text-sm text-mute">Describe a trip: budget, month and interests. Suggestions are ranked by the lowest fares found right now.</p>
        <form onSubmit={runPlan} className="flex gap-2"><input className="input" value={plan} onChange={(e) => setPlan(e.target.value)} maxLength={400} /><button className="btn-primary" disabled={pb}>{pb ? "Planning…" : "Plan"}</button></form>
        {pr && <div className="space-y-3"><p className="text-xs text-mute">Understood: {pr.understood.interests.join(", ") || "no specific interests"}{pr.understood.budget ? `, budget ${inr(pr.understood.budget)}` : ""}, around {pr.understood.date}.</p>
          {pr.suggestions.length === 0 ? <p className="text-sm text-mute">Nothing matched that budget. Try a higher budget or fewer filters.</p> : <div className="grid gap-3 sm:grid-cols-3">{pr.suggestions.map((s: any) => <Link key={s.iata} href={`/search?origin=${origin}&destination=${s.iata}&date=${s.departure_date}&adults=1`} className="rounded-xl border border-line p-3 text-ink no-underline hover:bg-mist"><b>{s.city}</b><div className="text-sm text-mute">{s.why}</div><div className="mt-1 font-semibold">from {inr(s.lowest_price)}</div></Link>)}</div>}
          <p className="text-xs text-mute">{pr.note}</p></div>}</section>
    </div>
  );
}
