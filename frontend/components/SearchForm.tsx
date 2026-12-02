"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import AirportInput from "./AirportInput";
import { todayPlus } from "@/lib/format";

export type SearchParams = { origin: string; destination: string; departure_date: string; return_date?: string; adults: number; children: number; infants: number; cabin: string; trip: string };
export default function SearchForm({ initial, compact }: { initial?: Partial<SearchParams>; compact?: boolean }) {
  const r = useRouter();
  const [s, setS] = useState<SearchParams>({ origin: "AMD", destination: "DEL", departure_date: todayPlus(21), adults: 1, children: 0, infants: 0, cabin: "economy", trip: "oneway", ...initial });
  const [multi, setMulti] = useState<{ origin: string; destination: string; date: string }[]>([{ origin: "AMD", destination: "DEL", date: todayPlus(21) }, { origin: "DEL", destination: "BOM", date: todayPlus(24) }]);
  const [err, setErr] = useState(""); const [flying, setFlying] = useState(false);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]); const [pill, setPill] = useState({ left: 4, width: 0 });
  useEffect(() => { const i = ["oneway", "round", "multi"].indexOf(s.trip); const el = tabs.current[i]; if (el) setPill({ left: el.offsetLeft, width: el.offsetWidth }); }, [s.trip]);
  const set = (k: keyof SearchParams, v: any) => setS((p) => ({ ...p, [k]: v }));
  const go = (e: React.FormEvent) => {
    e.preventDefault(); setErr("");
    if (s.trip !== "multi" && s.origin === s.destination) return setErr("Choose two different airports");
    if (s.infants > s.adults) return setErr("Each infant needs an adult");
    const q = new URLSearchParams(s.trip === "multi" ? { trip: "multi", legs: JSON.stringify(multi), adults: String(s.adults), cabin: s.cabin } :
      { origin: s.origin, destination: s.destination, date: s.departure_date, adults: String(s.adults), children: String(s.children), infants: String(s.infants), cabin: s.cabin, trip: s.trip, ...(s.trip === "round" && s.return_date ? { ret: s.return_date } : {}) });
    setFlying(true); setTimeout(() => r.push(`/search?${q}`), 450);
  };
  const swap = () => setS((p) => ({ ...p, origin: p.destination, destination: p.origin }));
  return (
    <form onSubmit={go} className={`glass spot spot-glass rounded-3xl ${compact ? "p-4" : "p-5 sm:p-6"}`} aria-label="Search flights">
      <div className="mb-4 tab-track bg-white/50 shadow-inner" role="tablist">
        <span className="tab-pill" style={{ left: pill.left, width: pill.width }} aria-hidden />
        {[["oneway", "One way"], ["round", "Round trip"], ["multi", "Multi-city"]].map(([k, l], i) => (
          <button key={k} ref={(el) => { tabs.current[i] = el; }} type="button" role="tab" aria-selected={s.trip === k} onClick={() => set("trip", k)}
            className={`tab-btn ${s.trip === k ? "text-white" : "text-mute hover:text-ink"}`}>{l}</button>))}
      </div>
      {s.trip === "multi" ? (
        <div className="space-y-3">
          {multi.map((l, i) => (
            <div key={i} className="grid gap-3 sm:grid-cols-[1fr_1fr_170px_auto]">
              <AirportInput id={`mo${i}`} label="From" value={l.origin} onChange={(v) => setMulti(multi.map((x, j) => j === i ? { ...x, origin: v } : x))} />
              <AirportInput id={`md${i}`} label="To" value={l.destination} onChange={(v) => setMulti(multi.map((x, j) => j === i ? { ...x, destination: v } : x))} />
              <div><label className="label">Date</label><input type="date" className="input" min={todayPlus(0)} value={l.date} onChange={(e) => setMulti(multi.map((x, j) => j === i ? { ...x, date: e.target.value } : x))} /></div>
              {multi.length > 2 && <button type="button" className="btn-ghost self-end" onClick={() => setMulti(multi.filter((_, j) => j !== i))}>Remove</button>}
            </div>))}
          {multi.length < 4 && <button type="button" className="btn-ghost" onClick={() => setMulti([...multi, { origin: multi[multi.length - 1].destination, destination: "BOM", date: todayPlus(28) }])}>+ Add flight</button>}
        </div>
      ) : (
        <div className="grid items-end gap-3 md:grid-cols-[1fr_auto_1fr_150px_150px]">
          <AirportInput id="from" label="From" value={s.origin} onChange={(v) => set("origin", v)} />
          <button type="button" onClick={swap} aria-label="Swap airports" className="btn-ghost swap mb-0.5 hidden h-10 w-10 !p-0 md:flex">⇄</button>
          <AirportInput id="to" label="To" value={s.destination} onChange={(v) => set("destination", v)} />
          <div><label className="label" htmlFor="dep">Depart</label><input id="dep" type="date" className="input" min={todayPlus(0)} value={s.departure_date} onChange={(e) => set("departure_date", e.target.value)} required /></div>
          <div><label className="label" htmlFor="ret">Return</label><input id="ret" type="date" className="input disabled:bg-mist" disabled={s.trip !== "round"} min={s.departure_date} value={s.return_date || ""} onChange={(e) => set("return_date", e.target.value)} /></div>
        </div>)}
      <div className="mt-4 grid items-end gap-3 grid-cols-3 sm:grid-cols-[repeat(3,90px)_160px_1fr]">
        {(["adults", "children", "infants"] as const).map((k) => (
          <div key={k}><label className="label capitalize" htmlFor={k}>{k}</label>
            <input id={k} type="number" className="input" min={k === "adults" ? 1 : 0} max={9} value={s[k]} onChange={(e) => set(k, Math.max(k === "adults" ? 1 : 0, Number(e.target.value) || 0))} /></div>))}
        <div className="col-span-3 sm:col-auto"><label className="label" htmlFor="cabin">Cabin</label>
          <select id="cabin" className="input" value={s.cabin} onChange={(e) => set("cabin", e.target.value)}>
            {["economy", "premium_economy", "business", "first"].map((c) => <option key={c} value={c}>{c.replace("_", " ")}</option>)}</select></div>
        <button data-magnetic className="btn-primary shine col-span-3 h-11 gap-2 sm:col-auto sm:ml-auto sm:w-52" type="submit" disabled={flying}><span>{flying ? "Finding fares" : "Search flights"}</span><span aria-hidden className={flying ? "takeoff" : ""}>✈</span></button>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-bad">{err}</p>}
    </form>
  );
}
