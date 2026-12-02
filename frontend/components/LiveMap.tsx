"use client";
import "leaflet/dist/leaflet.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type * as Leaflet from "leaflet";
import { api } from "@/lib/api";

const AIRPORTS: [string, number, number][] = [["DEL", 28.56, 77.1], ["BOM", 19.09, 72.87], ["BLR", 13.2, 77.71], ["MAA", 12.99, 80.17], ["CCU", 22.65, 88.45], ["HYD", 17.24, 78.43], ["AMD", 23.07, 72.63], ["GOI", 15.38, 73.83], ["COK", 10.15, 76.4], ["PNQ", 18.58, 73.92], ["JAI", 26.82, 75.81], ["LKO", 26.76, 80.88], ["GAU", 26.1, 91.59], ["SXR", 33.99, 74.77]];
const START = { lat: 22.5, lon: 80, zoom: 5 };
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const plane = (heading: number, on: boolean) => `<svg width="26" height="26" viewBox="-13 -13 26 26" style="transform:rotate(${heading}deg)"><path d="M0,-10 L2.2,-3 L10,2 L10,4 L2.2,1.8 L1.6,7.5 L4.2,9.4 L4.2,10.6 L0,9.6 L-4.2,10.6 L-4.2,9.4 L-1.6,7.5 L-2.2,1.8 L-10,4 L-10,2 L-2.2,-3 Z" fill="${on ? "#FF6B57" : "#16396B"}" stroke="#fff" stroke-width="1.3" stroke-linejoin="round"/></svg>`;

type AC = { icao24: string; callsign: string; lat: number; lon: number; altitude_m: number | null; speed_ms: number | null; heading: number | null; country: string };
export default function LiveMap() {
  const box = useRef<HTMLDivElement>(null); const map = useRef<Leaflet.Map | null>(null); const lib = useRef<typeof Leaflet | null>(null); const layer = useRef<Leaflet.LayerGroup | null>(null);
  const [ready, setReady] = useState(false);
  const [data, setData] = useState<{ aircraft: AC[]; retrieved_at: string; count: number } | null>(null); const [err, setErr] = useState(""); const [q, setQ] = useState("");
  const [sel, setSel] = useState<AC | null>(null); const [busy, setBusy] = useState(false); const [secs, setSecs] = useState(20);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const b = map.current?.getBounds();
      const p = b ? { lamin: clamp(b.getSouth(), -85, 85), lamax: clamp(b.getNorth(), -85, 85), lomin: clamp(b.getWest(), -180, 180), lomax: clamp(b.getEast(), -180, 180) } : { lamin: 6, lomin: 67, lamax: 37, lomax: 98 };
      setData(await api(`/tracker/live?lamin=${p.lamin.toFixed(2)}&lomin=${p.lomin.toFixed(2)}&lamax=${p.lamax.toFixed(2)}&lomax=${p.lomax.toFixed(2)}`)); setErr("");
    } catch (x: any) { setErr(x.message); }
    setBusy(false); setSecs(20);
  }, []);

  // create the map once
  useEffect(() => {
    let dead = false, timer: any, ro: ResizeObserver | undefined;
    (async () => {
      const L = (await import("leaflet")).default as typeof Leaflet; if (dead || !box.current) return; lib.current = L;
      const m = L.map(box.current, { center: [START.lat, START.lon], zoom: START.zoom, minZoom: 3, maxZoom: 11, zoomControl: true, worldCopyJump: true });
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors' }).addTo(m);
      AIRPORTS.forEach(([c, la, lo]) => L.circleMarker([la, lo], { radius: 4, color: "#fff", weight: 1.5, fillColor: "#7C5CFC", fillOpacity: 1 }).bindTooltip(c, { permanent: true, direction: "right", offset: [6, 0], className: "ap-label" }).addTo(m));
      layer.current = L.layerGroup().addTo(m); map.current = m;
      m.on("moveend", () => { clearTimeout(timer); timer = setTimeout(load, 700); });
      ro = new ResizeObserver(() => m.invalidateSize()); ro.observe(box.current);
      setReady(true); load();
    })();
    return () => { dead = true; clearTimeout(timer); ro?.disconnect(); map.current?.remove(); map.current = null; };
  }, [load]);

  useEffect(() => { const t = setInterval(() => setSecs((s) => { if (s <= 1) { load(); return 20; } return s - 1; }), 1000); return () => clearInterval(t); }, [load]);
  const shown = useMemo(() => (data?.aircraft || []).filter((a) => !q || a.callsign.toUpperCase().startsWith(q.toUpperCase())), [data, q]);

  // draw aircraft
  useEffect(() => {
    const L = lib.current, g = layer.current; if (!ready || !L || !g) return; g.clearLayers();
    shown.forEach((a) => { const on = sel?.icao24 === a.icao24;
      L.marker([a.lat, a.lon], { icon: L.divIcon({ className: "ac-marker", html: plane(a.heading ?? 0, on), iconSize: [26, 26], iconAnchor: [13, 13] }), title: a.callsign || a.icao24, zIndexOffset: on ? 1000 : 0, keyboard: false })
        .on("click", () => setSel(a)).addTo(g); });
  }, [shown, sel, ready]);

  const locate = () => map.current?.setView([START.lat, START.lon], START.zoom, { animate: true });
  const focusSel = () => sel && map.current?.setView([sel.lat, sel.lon], Math.max(map.current.getZoom(), 8), { animate: true });
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 text-sm"><i className={`live-dot ${err ? "!bg-bad" : ""}`} /><b>{err ? "Live data unavailable" : `${data?.count ?? "…"} aircraft in view`}</b><span className="text-mute">refreshes in {secs}s</span></div>
        <input className="input !w-44" placeholder="Filter callsign e.g. IGO" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter by callsign" />
        <button className="btn-ghost !py-1.5 text-xs" onClick={load} disabled={busy}>{busy ? "Updating…" : "Refresh now"}</button>
        <button className="btn-ghost !py-1.5 text-xs" onClick={locate}>Reset to India</button>
      </div>
      {err && <p className="rounded-xl bg-warn-50 p-3 text-sm text-warn">{err} The map still works; aircraft appear when live data is reachable.</p>}
      <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
        <div className="relative isolate overflow-hidden rounded-3xl border border-line bg-white p-1.5 shadow-card">
          <div ref={box} className="h-[460px] w-full overflow-hidden rounded-[1.1rem] sm:h-[560px]" role="application" aria-label="Live aircraft map. Drag to pan, scroll or pinch to zoom." />
          <p className="px-3 pb-1 pt-2 text-[11px] text-mute">Map © OpenStreetMap contributors. Aircraft: airplanes.live, adsb.lol and adsb.fi (community ADS-B), can lag and has gaps. Not for navigation.</p>
        </div>
        <aside className="glass spot spot-glass rounded-3xl p-4 text-sm lg:self-start">
          {sel ? (<div className="space-y-2">
            <div className="font-display text-xl font-semibold">{sel.callsign || sel.icao24}</div>
            <dl className="grid grid-cols-2 gap-y-1 text-mute"><dt>Altitude</dt><dd className="text-ink">{sel.altitude_m != null ? `${Math.round(sel.altitude_m * 3.281).toLocaleString("en-IN")} ft` : "n/a"}</dd>
              <dt>Speed</dt><dd className="text-ink">{sel.speed_ms != null ? `${Math.round(sel.speed_ms * 3.6)} km/h` : "n/a"}</dd>
              <dt>Heading</dt><dd className="text-ink">{sel.heading != null ? `${Math.round(sel.heading)}°` : "n/a"}</dd><dt>Registered in</dt><dd className="text-ink">{sel.country}</dd></dl>
            <button className="btn-ghost mt-1 w-full" onClick={focusSel}>Zoom to aircraft</button>
            {sel.callsign && <a className="btn-primary w-full no-underline text-white" target="_blank" rel="noopener noreferrer" href={`https://www.flightradar24.com/${encodeURIComponent(sel.callsign)}`}>Open on FlightRadar24 ↗</a>}
          </div>) : <p className="text-mute">Click an aircraft on the map to see its altitude, speed and heading, and open it on FlightRadar24. Pan or zoom and the list reloads for the area you are viewing.</p>}
        </aside>
      </div>
    </section>);
}
