"use client";
import { stopsLabel } from "@/lib/format";
import { Chip, VerifyBadge } from "./ui";
import Link from "next/link";
import { Price } from "./motion";

export default function RankingTiles({ r }: { r: any }) {
  const tile = (title: string, hint: string, x: any, tone: "brand" | "ok") => (
    <div className={`card lift spot fade-up flex-1 p-4 ${tone === "ok" ? "border-ok/30" : "border-brand/30"}`}>
      <div className="flex items-center justify-between"><div className="font-display font-semibold">{title}</div><Chip tone={tone}>{hint}</Chip></div>
      {x ? (<>
        <Price minor={x.total} className="mt-2 block font-display text-3xl font-bold" />
        <div className="mt-1 text-sm text-mute">{x.seller_name} · {stopsLabel(x.stops)}</div>
        <div className="mt-2 flex flex-wrap gap-1.5"><VerifyBadge s={x.verification_status} />{x.trust_label && <span className="text-xs text-mute">{x.trust_label}</span>}</div>
        <Link href={`/flights/${x.offer_id}`} className="btn-ghost mt-3 w-full no-underline">View this fare</Link>
      </>) : <p className="mt-3 text-sm text-mute">No trusted seller offers this trip yet. Sellers need enough evidence before they can be marked trusted.</p>}
    </div>);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {tile("Absolute cheapest", "Lowest total price", r.absolute_cheapest, "brand")}
      {tile("Cheapest trusted", "Trusted sellers only", r.cheapest_trusted, "ok")}
    </div>
  );
}
