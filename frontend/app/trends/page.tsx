"use client";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import AirportInput from "@/components/AirportInput";
import { api } from "@/lib/api";
import { day, inr, todayPlus } from "@/lib/format";
import { Chip, ErrorBox, Field, Spinner } from "@/components/ui";

export default function Trends() {
  const [f, setF] = useState({ origin: "AMD", destination: "DEL", date: todayPlus(30) }); const [d, setD] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => { e.preventDefault(); setBusy(true); setErr(""); try { setD(await api(`/insights/trends?origin=${f.origin}&destination=${f.destination}&departure_date=${f.date}`)); } catch (x: any) { setErr(x.message); } setBusy(false); };
  const series = d?.by_departure_date.filter((x: any) => x.min_price).map((x: any) => ({ label: day(x.date), price: Math.round(x.min_price / 100), ahead: x.days_ahead }));
  const hist = d?.history.map((x: any) => ({ label: x.date.slice(5), price: Math.round(x.min_price / 100) }));
  const Chart = ({ data, title }: { data: any[]; title: string }) => (
    <section className="card p-5"><h2 className="mb-3 font-semibold">{title}</h2>{data.length < 2 ? <p className="text-sm text-mute">Not enough data points yet.</p> : (
      <div className="h-64"><ResponsiveContainer><LineChart data={data}><CartesianGrid stroke="#E3E8F0" vertical={false} /><XAxis dataKey="label" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v / 1000}k`} width={50} /><Tooltip formatter={(v: any) => [`₹${Number(v).toLocaleString("en-IN")}`, "Lowest fare"]} /><Line type="monotone" dataKey="price" stroke="#1D5FD1" strokeWidth={2.5} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div>)}</section>);
  return (
    <div className="container-x space-y-5 py-8"><h1 className="text-3xl font-semibold">Fare trends</h1>
      <form onSubmit={go} className="card grid items-end gap-3 p-5 md:grid-cols-[1fr_1fr_180px_auto]"><AirportInput id="to1" label="From" value={f.origin} onChange={(v) => setF({ ...f, origin: v })} /><AirportInput id="td1" label="To" value={f.destination} onChange={(v) => setF({ ...f, destination: v })} /><Field label="Travel date"><input type="date" className="input" min={todayPlus(0)} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field><button className="btn-primary h-11">Show trends</button></form>
      {busy && <Spinner label="Reading prices" />}{err && <ErrorBox msg={err} />}
      {d && (<>
        <section className="card flex flex-wrap items-center justify-between gap-3 p-5"><div><div className="text-sm text-mute">Lowest fare right now</div><div className="font-display text-3xl font-bold">{inr(d.current_lowest)}</div></div>
          <div className="max-w-md text-sm"><Chip tone={d.insight.level === "low" ? "ok" : d.insight.level === "high" ? "warn" : "mute"}>{d.insight.level === "unknown" ? "Not enough history" : `${d.insight.level} for this route`}</Chip><p className="mt-1 text-mute">{d.insight.message}{d.insight.median && ` Typical: ${inr(d.insight.median)}.`}</p></div></section>
        <Chart data={series} title="Lowest fare by departure date (next 90 days)" /><Chart data={hist} title="How this date's price has moved" />
        <p className="text-xs text-mute">{d.disclaimer}</p></>)}
    </div>
  );
}
