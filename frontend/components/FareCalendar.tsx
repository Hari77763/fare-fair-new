"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { inr } from "@/lib/format";
import { Spinner } from "./ui";

type Day = { date: string; min_price: number | null; offers: number; is_simulated: boolean };
const WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const ym = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const shift = (m: string, n: number) => { const [y, mo] = m.split("-").map(Number); return ym(new Date(y, mo - 1 + n, 1)); };

// green (cheap) -> amber -> red (expensive), by position between the month's cheapest and dearest day
function heat(p: number, lo: number, hi: number) {
  const t = hi === lo ? 0 : (p - lo) / (hi - lo); const hue = 150 - t * 150; return { bg: `hsl(${hue} 70% 92%)`, bd: `hsl(${hue} 55% 55%)`, fg: `hsl(${hue} 60% 22%)` };
}

export default function FareCalendar({ origin, destination, adults = 1, cabin = "economy", selected, onPick, initialMonth }: {
  origin: string; destination: string; adults?: number; cabin?: string; selected?: string; onPick: (date: string) => void; initialMonth?: string }) {
  const [month, setMonth] = useState(initialMonth || ym(new Date())); const [data, setData] = useState<any>(null); const [err, setErr] = useState(""); const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    setLoading(true); setErr(""); setData(null);
    try { setData(await api(`/search/calendar?${new URLSearchParams({ origin, destination, month, adults: String(adults), cabin })}`)); } catch (e: any) { setErr(e.message); }
    setLoading(false);
  }, [origin, destination, month, adults, cabin]);
  useEffect(() => { load(); }, [load]);
  const cells = useMemo(() => {
    if (!data) return []; const first = new Date(month + "-01T00:00:00"); const lead = (first.getDay() + 6) % 7;
    const map = new Map<string, Day>((data.days as Day[]).map((d) => [d.date, d]));
    const total = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
    return [...Array(lead).fill(null), ...Array.from({ length: total }, (_, i) => { const date = `${month}-${String(i + 1).padStart(2, "0")}`; return map.get(date) || { date, min_price: null, offers: 0, is_simulated: false }; })] as (Day | null)[];
  }, [data, month]);
  const { min, max, cheapest_date } = data?.stats || {};
  const title = new Date(month + "-01T00:00:00").toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  return (
    <section className="glass spot spot-glass rounded-3xl p-4 sm:p-5" aria-label="Fare calendar">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div><h3 className="font-display text-lg font-semibold">Fare calendar · {origin} → {destination}</h3><p className="text-xs text-mute">Lowest total per day. Green is cheaper, red is dearer.</p></div>
        <div className="flex items-center gap-1">
          <button className="btn-ghost !px-3 !py-1.5" onClick={() => setMonth(shift(month, -1))} disabled={month <= ym(new Date())} aria-label="Previous month">‹</button>
          <div className="min-w-[130px] text-center text-sm font-medium">{title}</div>
          <button className="btn-ghost !px-3 !py-1.5" onClick={() => setMonth(shift(month, 1))} aria-label="Next month">›</button></div>
      </div>
      {loading && <div className="grid grid-cols-7 gap-1.5">{Array.from({ length: 35 }).map((_, i) => <div key={i} className="skeleton h-14 rounded-xl" />)}<div className="col-span-7 mt-2"><Spinner label="Checking fares for each day…" /></div></div>}
      {err && <p className="rounded-xl bg-bad-50 p-3 text-sm text-bad">{err} <button className="underline" onClick={load}>Retry</button></p>}
      {data && (<>
        <div className="grid grid-cols-7 gap-1.5 text-center text-[11px] font-medium text-mute">{WD.map((d) => <div key={d}>{d}</div>)}</div>
        <div className="mt-1.5 grid grid-cols-7 gap-1.5">
          {cells.map((c, i) => {
            if (!c) return <div key={i} />;
            const dn = Number(c.date.slice(8)); const past = c.date < new Date().toISOString().slice(0, 10);
            if (!c.min_price) return <div key={c.date} className="grid h-14 place-items-center rounded-xl bg-mist/60 text-xs text-mute/60">{dn}</div>;
            const h = heat(c.min_price, min, max); const isSel = c.date === selected; const best = c.date === cheapest_date;
            return (
              <button key={c.date} disabled={past} onClick={() => onPick(c.date)} title={`${c.date}: ${inr(c.min_price)}`} aria-label={`${c.date} from ${inr(c.min_price)}`}
                style={{ background: h.bg, borderColor: isSel ? "#1D5FD1" : h.bd, color: h.fg, animationDelay: `${i * 12}ms` }}
                className={`fade-up relative h-14 rounded-xl border text-left transition hover:z-10 hover:scale-110 hover:shadow-lg active:scale-95 ${isSel ? "ring-2 ring-brand" : ""}`}>
                <span className="absolute left-1.5 top-1 text-[10px] opacity-70">{dn}</span>
                <span className="absolute inset-x-0 bottom-1.5 text-center text-[11px] font-semibold sm:text-xs">{inr(c.min_price).replace("₹", "₹")}</span>
                {best && <span className="absolute -right-1 -top-1 rounded-full bg-ok px-1.5 text-[9px] font-bold text-white">Best</span>}
              </button>);
          })}
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-mute">
          <div className="flex items-center gap-2"><span>{min ? inr(min) : "—"}</span><span className="h-2 w-28 rounded-full" style={{ background: "linear-gradient(90deg, hsl(150 70% 70%), hsl(75 70% 70%), hsl(0 70% 70%))" }} /><span>{max ? inr(max) : "—"}</span></div>
          <span>{data.days.some((d: Day) => d.is_simulated) ? "Includes simulated demo fares. " : ""}Prices change; check before booking.</span></div>
      </>)}
    </section>);
}
