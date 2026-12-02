"use client";
export type Filters = { direct_only: boolean; trusted_only: boolean; verified_only: boolean; refundable_only: boolean; airlines: string[]; sources: string[]; max_price: number | null; dep_from_hour: number | null; dep_to_hour: number | null; min_checked_bag_kg: number | null; sort: string };
export const defaultFilters: Filters = { direct_only: false, trusted_only: false, verified_only: false, refundable_only: false, airlines: [], sources: [], max_price: null, dep_from_hour: null, dep_to_hour: null, min_checked_bag_kg: null, sort: "best" };

export default function FilterPanel({ f, set, airlines, sources, maxSeen }: { f: Filters; set: (f: Filters) => void; airlines: string[]; sources: string[]; maxSeen: number }) {
  const up = (p: Partial<Filters>) => set({ ...f, ...p });
  const Check = ({ k, label }: { k: "direct_only" | "trusted_only" | "verified_only" | "refundable_only"; label: string }) => (
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f[k]} onChange={(e) => up({ [k]: e.target.checked } as any)} />{label}</label>);
  const slots: [string, number | null, number | null][] = [["Any time", null, null], ["Morning (5–12)", 5, 12], ["Afternoon (12–17)", 12, 17], ["Evening (17–22)", 17, 22], ["Night (22–5)", 22, 29]];
  return (
    <aside className="card space-y-5 p-4" aria-label="Filters">
      <div><label className="label" htmlFor="sort">Sort by</label>
        <select id="sort" className="input" value={f.sort} onChange={(e) => up({ sort: e.target.value })}>
          <option value="best">Best overall</option><option value="cheapest">Cheapest</option><option value="fastest">Fastest</option><option value="earliest">Earliest departure</option><option value="latest">Latest departure</option></select></div>
      <div className="space-y-2"><div className="label">Show only</div><Check k="direct_only" label="Non-stop" /><Check k="trusted_only" label="Trusted sellers" /><Check k="verified_only" label="Verified prices" /><Check k="refundable_only" label="Refundable fares" /></div>
      <div><label className="label" htmlFor="mp">Max price: {f.max_price ? "₹" + Math.round(f.max_price / 100).toLocaleString("en-IN") : "any"}</label>
        <input id="mp" type="range" className="w-full" min={0} max={Math.max(maxSeen, 100000)} step={50000} value={f.max_price ?? Math.max(maxSeen, 100000)}
          onChange={(e) => { const v = Number(e.target.value); up({ max_price: v >= Math.max(maxSeen, 100000) ? null : v }); }} /></div>
      <div><label className="label" htmlFor="dep">Departure time</label>
        <select id="dep" className="input" value={`${f.dep_from_hour}-${f.dep_to_hour}`} onChange={(e) => { const s = slots.find((x) => `${x[1]}-${x[2]}` === e.target.value)!; up({ dep_from_hour: s[1], dep_to_hour: s[2] }); }}>
          {slots.map((s) => <option key={s[0]} value={`${s[1]}-${s[2]}`}>{s[0]}</option>)}</select></div>
      <div><label className="label" htmlFor="bag">Checked baggage</label>
        <select id="bag" className="input" value={f.min_checked_bag_kg ?? ""} onChange={(e) => up({ min_checked_bag_kg: e.target.value ? Number(e.target.value) : null })}>
          <option value="">Any</option><option value="15">15 kg or more</option><option value="20">20 kg or more</option><option value="30">30 kg or more</option></select></div>
      {sources.length > 0 && <div><div className="label">Booking site (source)</div><div className="space-y-1.5">{sources.map((a) => (
        <label key={a} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.sources.includes(a)} onChange={(e) => up({ sources: e.target.checked ? [...f.sources, a] : f.sources.filter((x) => x !== a) })} />{a}</label>))}</div></div>}
      {airlines.length > 0 && <div><div className="label">Airlines</div><div className="space-y-1.5">{airlines.map((a) => (
        <label key={a} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.airlines.includes(a)} onChange={(e) => up({ airlines: e.target.checked ? [...f.airlines, a] : f.airlines.filter((x) => x !== a) })} />{a}</label>))}</div></div>}
      <button className="btn-ghost w-full" onClick={() => set(defaultFilters)}>Reset filters</button>
    </aside>
  );
}
