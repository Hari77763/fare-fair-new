"use client";
import { inr } from "@/lib/format";
export default function SeatMap({ map, chosen, onPick, mine }: { map: any; chosen: Record<string, number>; onPick: (seat: string) => void; mine: string | undefined }) {
  const rows: Record<number, any[]> = {};
  map.seats.forEach((s: any) => { (rows[s.row] ||= []).push(s); });
  const groups: string[] = map.groups;
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-3 text-xs text-mute">
        <span><i className="mr-1 inline-block h-3 w-3 rounded bg-white ring-1 ring-line" />Available</span><span><i className="mr-1 inline-block h-3 w-3 rounded bg-brand" />Yours</span>
        <span><i className="mr-1 inline-block h-3 w-3 rounded bg-slate-300" />Taken</span><span><i className="mr-1 inline-block h-3 w-3 rounded bg-warn-50 ring-1 ring-warn/40" />Extra legroom / front</span></div>
      <div className="max-h-96 overflow-auto rounded-xl border border-line bg-mist p-3">
        {Object.entries(rows).map(([r, seats]) => (
          <div key={r} className="mb-1 flex items-center justify-center gap-1">
            <span className="w-6 text-right text-[10px] text-mute">{r}</span>
            {groups.map((g, gi) => (
              <div key={gi} className={`flex gap-1 ${gi ? "ml-4" : ""}`}>
                {g.split("").map((l) => {
                  const s = seats.find((x) => x.letter === l); if (!s) return <span key={l} className="w-8" />;
                  const taken = s.state !== "available" && s.seat !== mine; const isMine = s.seat === mine; const taken2 = Object.keys(chosen).includes(s.seat) && !isMine;
                  const special = s.price > 0;
                  return <button key={l} type="button" disabled={taken || taken2 || s.restricted} onClick={() => onPick(s.seat)} aria-label={`Seat ${s.seat}, ${s.price ? inr(s.price) : "free"}${taken ? ", taken" : ""}`} title={`${s.seat} · ${s.price ? inr(s.price) : "Free"}`}
                    className={`h-8 w-8 rounded text-[10px] font-medium ${isMine ? "bg-brand text-white" : taken || taken2 ? "bg-slate-300 text-slate-500" : s.restricted ? "bg-slate-200 text-slate-400" : special ? "bg-warn-50 ring-1 ring-warn/40 hover:bg-warn/20" : "bg-white ring-1 ring-line hover:bg-brand-50"}`}>{l}</button>;
                })}
              </div>))}
          </div>))}
      </div>
      {map.notes?.map((n: string) => <p key={n} className="mt-2 text-xs text-mute">{n}</p>)}
    </div>
  );
}
