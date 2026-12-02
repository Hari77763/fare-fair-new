"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { day, inr } from "@/lib/format";
import FilterPanel, { Filters, defaultFilters } from "./FilterPanel";
import FlightCard from "./FlightCard";
import FareCalendar from "./FareCalendar";
import CompareSites from "./CompareSites";
import RankingTiles from "./RankingTiles";
import { Empty, ErrorBox, Spinner, Chip } from "./ui";

type Leg = { origin: string; destination: string; date: string };
type Props = { leg: Leg; adults: number; children: number; infants: number; cabin: string; selected: number | null; onSelect: (offerId: number, journey: any) => void; onCompare: (id: number) => void; selectable: boolean };

function filterQuery(f: Filters) {
  const q = new URLSearchParams();
  if (f.direct_only) q.set("direct_only", "true"); if (f.trusted_only) q.set("trusted_only", "true");
  if (f.verified_only) q.set("verified_only", "true"); if (f.refundable_only) q.set("refundable_only", "true");
  f.airlines.forEach((a) => q.append("airlines", a)); f.sources.forEach((a) => q.append("sources", a));
  if (f.max_price) q.set("max_price", String(f.max_price));
  if (f.dep_from_hour != null) q.set("dep_from_hour", String(f.dep_from_hour));
  if (f.dep_to_hour != null) q.set("dep_to_hour", String(Math.min(f.dep_to_hour, 24)));
  if (f.min_checked_bag_kg) q.set("min_checked_bag_kg", String(f.min_checked_bag_kg));
  q.set("sort", f.sort);
  return q.toString();
}

export default function LegResults({ leg, adults, children, infants, cabin, selected, onSelect, onCompare, selectable }: Props) {
  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const [data, setData] = useState<any>(null);
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [searchId, setSearchId] = useState<number | null>(null);
  const [done, setDone] = useState(false);
  const [err, setErr] = useState("");
  const [flex, setFlex] = useState<any[] | null>(null); const [cal, setCal] = useState(false);
  const [combos, setCombos] = useState<any | null>(null);
  const [comboLoading, setComboLoading] = useState(false);
  const es = useRef<EventSource | null>(null);
  const allAirlines = useRef<Set<string>>(new Set());
  const maxSeen = useRef(0);
  const allSources = useRef<Set<string>>(new Set());

  const key = `${leg.origin}${leg.destination}${leg.date}${adults}${children}${infants}${cabin}`;
  useEffect(() => {
    setData(null); setDone(false); setErr(""); setSuppliers([]); setFlex(null); setCombos(null); setFilters(defaultFilters); allAirlines.current = new Set(); allSources.current = new Set(); maxSeen.current = 0;
    const q = new URLSearchParams({ origin: leg.origin, destination: leg.destination, departure_date: leg.date, adults: String(adults), children: String(children), infants: String(infants), cabin });
    const src = new EventSource(`/api/search/stream?${q}`); es.current = src;
    src.addEventListener("start", (e: any) => { const d = JSON.parse(e.data); setSearchId(d.search_id); setSuppliers(d.suppliers.map((s: any) => ({ ...s, status: "searching" }))); });
    src.addEventListener("results", (e: any) => {
      const d = JSON.parse(e.data); setData(d); setSuppliers((p) => p.map((s) => d.suppliers.find((x: any) => x.key === s.key) || s));
      d.journeys.forEach((j: any) => { j.airline_names.forEach((a: string) => allAirlines.current.add(a)); j.fare_products.forEach((f: any) => f.offers.forEach((o: any) => { allSources.current.add(o.seller_name); maxSeen.current = Math.max(maxSeen.current, o.price.total); })); });
    });
    src.addEventListener("done", () => { setDone(true); src.close(); });
    src.onerror = () => { src.close(); setDone(true); setData((d: any) => { if (!d) setErr("We could not reach the search service. Please try again."); return d; }); };
    return () => src.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const refilter = useCallback(async (f: Filters) => {
    setFilters(f);
    if (!searchId || !done) return;
    try { const d = await api(`/search/${searchId}?${filterQuery(f)}`); setData((p: any) => ({ ...p, ...d })); } catch (e: any) { setErr(e.message); }
  }, [searchId, done]);

  const loadFlex = async () => { try { const q = new URLSearchParams({ origin: leg.origin, destination: leg.destination, departure_date: leg.date, adults: String(adults), cabin }); setFlex((await api(`/search/flex?${q}`)).days); } catch (e: any) { setErr(e.message); } };
  const loadCombos = async () => { setComboLoading(true); try { const q = new URLSearchParams({ origin: leg.origin, destination: leg.destination, departure_date: leg.date, adults: String(adults), cabin }); setCombos(await api(`/search/combinations?${q}`)); } catch (e: any) { setErr(e.message); } setComboLoading(false); };

  const journeys: any[] = data?.journeys || [];
  const simulated = suppliers.some((s) => s.is_simulated);
  const minFlex = useMemo(() => flex ? Math.min(...flex.filter((d) => d.min_price).map((d) => d.min_price)) : 0, [flex]);

  return (
    <div className="space-y-5">
      <div className="card flex flex-wrap items-center gap-2 p-3 text-sm">
        <span className="flex items-center gap-2 font-medium">{!done && <i className="live-dot" />}{done ? "Suppliers checked" : "Checking suppliers"}:</span>
        {suppliers.map((s) => (
          <Chip key={s.key + s.status} tone={(s.status === "ok" || s.status === "cache") ? "ok" : s.status === "searching" ? "mute" : "warn"}>
            {s.name}{s.status === "searching" ? " …" : (s.status === "ok" || s.status === "cache") ? ` · ${s.result_count}` : ` · ${s.status}`}</Chip>))}
        {!done && <Spinner label="" />}
      </div>
      {err && <ErrorBox msg={err} />}
      {data?.rankings && <RankingTiles r={data.rankings} />}
      <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
        <FilterPanel f={filters} set={refilter} airlines={[...allAirlines.current].sort()} sources={[...allSources.current].sort()} maxSeen={maxSeen.current} />
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">{journeys.length} flight{journeys.length === 1 ? "" : "s"} · {leg.origin} → {leg.destination} · {day(leg.date)}</h2>
            <div className="flex gap-2"><button className="btn-ghost text-xs" onClick={() => setCal(!cal)}>{cal ? "Hide calendar" : "Fare calendar"}</button><button className="btn-ghost text-xs" onClick={loadFlex}>Flexible dates</button><button className="btn-ghost text-xs" onClick={loadCombos} disabled={comboLoading}>{comboLoading ? "Looking…" : "Smart combinations"}</button></div>
          </div>
          {!simulated && journeys.length > 0 && <div className="rounded-xl border border-line bg-white px-4 py-2 text-xs text-mute">Fares come from the Aviasales price index (direct flights only) and may be hours or days old. Pick a flight and you continue on the seller&apos;s site to see the live price and book.</div>}
          {simulated && <div className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-2 text-sm text-navy-700">Simulated results: demo data from sample suppliers, not real fares.</div>}
          {cal && <div className="mb-4"><FareCalendar origin={leg.origin} destination={leg.destination} adults={adults} cabin={cabin} selected={leg.date} initialMonth={leg.date.slice(0, 7)} onPick={(date) => { const u = new URL(window.location.href); u.searchParams.set("date", date); window.location.href = u.toString(); }} /></div>}
          {flex && (
            <div className="card overflow-x-auto p-3"><div className="flex min-w-max gap-2">{flex.map((d) => (
              <div key={d.date} className={`w-24 rounded-xl border p-2 text-center text-xs ${d.is_selected ? "border-brand bg-brand-50" : "border-line"}`}>
                <div className="text-mute">{day(d.date)}</div><div className={`mt-1 font-semibold ${d.min_price === minFlex ? "text-ok" : ""}`}>{d.min_price ? inr(d.min_price) : "—"}</div></div>))}</div></div>)}
          {combos && (
            <div className="card space-y-3 p-4"><div className="font-display font-semibold">Smart combinations (self-transfer)</div>
              <p className="text-sm text-warn">{combos.notice}</p>
              {combos.combinations.length === 0 && <p className="text-sm text-mute">No cheaper combination found for this trip.</p>}
              {combos.combinations.map((c: any) => (
                <div key={c.hub} className="rounded-xl border border-line p-3 text-sm">
                  <div className="flex flex-wrap justify-between gap-2"><b>via {c.hub_city} ({c.hub}) · {Math.round(c.layover_minutes / 60)}h layover</b><b>{inr(c.total)}{c.saving_vs_protected > 0 && <span className="ml-2 text-ok">saves {inr(c.saving_vs_protected)}</span>}</b></div>
                  <ul className="mt-2 list-disc pl-5 text-xs text-mute">{c.warnings.map((w: string) => <li key={w}>{w}</li>)}</ul>
                </div>))}
            </div>)}
          {!data && !err && <div className="space-y-3">{[0, 1, 2].map((i) => <div key={i} className="card skeleton h-28" />)}</div>}
          {done && journeys.length === 0 && !err && suppliers.length === 0 && <><Empty title="Live fares are not connected yet" body="We cannot show prices right now, but you can compare this trip on other flight sites below." /><CompareSites prominent leg={leg} adults={adults} cabin={cabin} /></>}
          {done && journeys.length === 0 && !err && suppliers.length > 0 && <Empty title="No flights match" body="Try removing a filter, changing the date, or enabling flexible dates." action={<button className="btn-ghost" onClick={() => refilter(defaultFilters)}>Reset filters</button>} />}
          {journeys.map((j, i) => <div key={j.journey_id} style={{ ["--d" as any]: `${Math.min(i, 8) * 60}ms` }} className="fade-up"><FlightCard j={j} selectable={selectable} selectedOffer={selected} onSelect={(id) => onSelect(id, j)} onCompare={onCompare} /></div>)}
          {done && journeys.length > 0 && <CompareSites leg={leg} adults={adults} cabin={cabin} />}
        </div>
      </div>
    </div>
  );
}
