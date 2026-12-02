"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import AirportInput from "@/components/AirportInput";
import FareCalendar from "@/components/FareCalendar";

export default function CalendarPage() {
  const r = useRouter(); const [o, setO] = useState("AMD"); const [d, setD] = useState("DEL");
  return (
    <div className="container-x space-y-5 py-10">
      <div><h1 className="text-3xl font-semibold">Fare calendar</h1><p className="mt-1 text-mute">Find the cheapest day to fly. Click a day to see that day&apos;s flights.</p></div>
      <div className="glass grid gap-3 rounded-3xl p-4 sm:grid-cols-2"><AirportInput id="co" label="From" value={o} onChange={setO} /><AirportInput id="cd" label="To" value={d} onChange={setD} /></div>
      {o !== d && <FareCalendar origin={o} destination={d} onPick={(date) => r.push(`/search?origin=${o}&destination=${d}&date=${date}&adults=1`)} />}
    </div>);
}
