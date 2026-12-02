"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function CompareSites({ leg, adults, children = 0, infants = 0, cabin, prominent = false }: { leg: { origin: string; destination: string; date: string }; adults: number; children?: number; infants?: number; cabin: string; prominent?: boolean }) {
  const [sites, setSites] = useState<{ name: string; note: string; url: string }[]>([]);
  useEffect(() => {
    const q = new URLSearchParams({ origin: leg.origin, destination: leg.destination, departure_date: leg.date, adults: String(adults), children: String(children), infants: String(infants), cabin });
    api(`/search/sites?${q}`).then((d) => setSites(d.sites)).catch(() => setSites([]));
  }, [leg.origin, leg.destination, leg.date, adults, children, infants, cabin]);
  if (!sites.length) return null;
  return (
    <section className={`glass spot spot-glass rounded-3xl p-4 sm:p-5 ${prominent ? "" : ""}`} aria-label="Compare on other sites">
      <h3 className="font-display text-lg font-semibold">{prominent ? `Compare ${leg.origin} → ${leg.destination} on these sites` : "Also compare on"}</h3>
      <p className="mb-3 text-xs text-mute">Opens each site with your trip filled in. Prices and booking happen on their site, not ours.</p>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {sites.map((s, i) => (
          <a key={s.name} href={s.url} target="_blank" rel="noopener noreferrer" style={{ ["--d" as any]: `${i * 50}ms` }}
            className="fade-up lift spot flex items-center justify-between rounded-2xl border border-line bg-white/70 px-4 py-3 text-ink no-underline">
            <span><b className="block">{s.name}</b><span className="text-xs text-mute">{s.note}</span></span><span aria-hidden className="text-brand">↗</span>
          </a>))}
      </div>
    </section>);
}
