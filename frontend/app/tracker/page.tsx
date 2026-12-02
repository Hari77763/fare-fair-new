"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Chip, ErrorBox, Field } from "@/components/ui";
import LiveMap from "@/components/LiveMap";
export default function Tracker() {
  const [fn, setFn] = useState(""); const [d, setD] = useState<any>(null); const [err, setErr] = useState("");
  const go = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); setD(null); try { setD(await api(`/tracker/${encodeURIComponent(fn)}`)); } catch (x: any) { setErr(x.message); } };
  return (<div className="container-x space-y-8 py-10"><div><h1 className="text-3xl font-semibold">Track flights live</h1><p className="mt-1 text-mute">Live aircraft over India, or look up one flight number.</p></div><LiveMap /><div className="max-w-2xl space-y-5"><h2 className="text-xl font-semibold">Look up a flight number</h2>
    <form onSubmit={go} className="card flex items-end gap-3 p-5"><div className="flex-1"><Field label="Flight number"><input className="input" placeholder="6E 2045" value={fn} onChange={(e) => setFn(e.target.value)} required /></Field></div><button className="btn-primary h-11">Track</button></form>
    {err && <ErrorBox msg={err} />}
    {d && <section className="card space-y-3 p-5"><div className="flex items-center justify-between"><h2 className="text-xl font-semibold">{d.flight_number} · {d.airline}</h2><Chip tone={d.status === "delayed" ? "warn" : "ok"}>{String(d.status).replace("_", " ")}</Chip></div>
      <div className="grid gap-4 sm:grid-cols-2 text-sm"><div><div className="label">Departure</div><b>{d.departure?.airport || d.departure?.iata}</b><div>{d.departure?.scheduled}</div>{d.departure?.terminal && <div className="text-mute">Terminal {d.departure.terminal}{d.departure.gate ? ` · Gate ${d.departure.gate}` : ""}</div>}{d.departure?.delay_minutes > 0 && <div className="text-warn">Delayed {d.departure.delay_minutes} min</div>}</div>
        <div><div className="label">Arrival</div><b>{d.arrival?.airport || d.arrival?.iata}</b><div>{d.arrival?.scheduled}</div></div></div>
      <p className={`text-xs ${d.is_simulated ? "text-brand" : "text-mute"}`}>{d.note}</p>{d.fr24_url && <a className="btn-ghost no-underline" target="_blank" rel="noopener noreferrer" href={d.fr24_url}>View on FlightRadar24 ↗</a>}</section>}</div></div>);
}
