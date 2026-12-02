"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export type Airport = { iata: string; city: string; name: string; country: string };
export default function AirportInput({ label, value, onChange, id }: { label: string; value: string; onChange: (iata: string) => void; id: string }) {
  const [q, setQ] = useState(value); const [opts, setOpts] = useState<Airport[]>([]); const [open, setOpen] = useState(false);
  const t = useRef<any>(null);
  useEffect(() => { setQ(value); }, [value]);
  const search = (s: string) => {
    setQ(s); clearTimeout(t.current);
    t.current = setTimeout(async () => { try { setOpts(await api(`/airports?q=${encodeURIComponent(s)}`)); setOpen(true); } catch { setOpts([]); } }, 150);
  };
  return (
    <div className="relative">
      <label htmlFor={id} className="label">{label}</label>
      <input id={id} className="input" value={q} autoComplete="off" onFocus={(e) => { e.currentTarget.select(); search(""); }} onChange={(e) => search(e.target.value)}
        onBlur={() => setTimeout(() => setOpen(false), 150)} placeholder="City or airport" />
      {open && opts.length > 0 && (
        <ul className="absolute z-30 mt-1 max-h-64 w-full overflow-auto rounded-xl border border-line bg-white py-1 shadow-card" role="listbox">
          {opts.slice(0, 8).map((a) => (
            <li key={a.iata} role="option" aria-selected={a.iata === value} className="cursor-pointer px-3 py-2 text-sm hover:bg-mist"
              onMouseDown={() => { onChange(a.iata); setQ(a.iata); setOpen(false); }}>
              <span className="font-semibold">{a.city}</span> <span className="text-mute">({a.iata}) · {a.name}</span>
            </li>))}
        </ul>)}
    </div>
  );
}
