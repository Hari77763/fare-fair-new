"use client";
import { inr } from "@/lib/format";

export function Chip({ tone, children }: { tone: "ok" | "warn" | "bad" | "brand" | "mute"; children: React.ReactNode }) {
  const c = { ok: "bg-ok-50 text-ok", warn: "bg-warn-50 text-warn", bad: "bg-bad-50 text-bad", brand: "bg-brand-50 text-brand", mute: "bg-mist text-mute" }[tone];
  return <span className={`chip ${c}`}>{children}</span>;
}
export const VerifyBadge = ({ s }: { s: string }) =>
  s === "verified" ? <Chip tone="ok">✓ Verified</Chip> : s === "unavailable" ? <Chip tone="bad">Unavailable</Chip> : <Chip tone="warn">Needs refresh</Chip>;
export const TrustBadge = ({ t }: { t: { label: string; trusted: boolean; rated: boolean } }) =>
  t.trusted ? <Chip tone="ok">Trusted seller</Chip> : t.rated ? <Chip tone="warn">{t.label}</Chip> : <Chip tone="mute">Not yet rated</Chip>;
export const SimBadge = () => <Chip tone="brand">Simulated</Chip>;

export function PriceBreakdown({ p }: { p: any }) {
  const rows: [string, number][] = [["Base fare", p.base_fare], ["Taxes & charges", p.taxes], ["Seller fee", p.supplier_fee], ["Payment fee", p.payment_fee], ["Other mandatory fees", p.other_mandatory_fees]];
  return (
    <dl className="space-y-1 text-sm">
      {rows.filter(([, v]) => v > 0 || rows[0][1] === v).map(([l, v]) => <div key={l} className="flex justify-between"><dt className="text-mute">{l}</dt><dd>{inr(v)}</dd></div>)}
      <div className="flex justify-between"><dt className="text-mute">FareFair fee</dt><dd className="text-ok">₹0</dd></div>
      <div className="flex justify-between border-t border-line pt-1 font-semibold"><dt>Total</dt><dd>{inr(p.total)}</dd></div>
    </dl>
  );
}
export function Spinner({ label = "Loading" }: { label?: string }) {
  return <div role="status" className="flex items-center gap-2 text-sm text-mute"><span className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-brand" />{label}</div>;
}
export function ErrorBox({ msg }: { msg: string }) { return <div role="alert" className="rounded-xl border border-bad/30 bg-bad-50 p-3 text-sm text-bad">{msg}</div>; }
export function Empty({ title, body, action }: { title: string; body?: string; action?: React.ReactNode }) {
  return <div className="card p-10 text-center"><div className="font-display text-lg font-semibold">{title}</div>{body && <p className="mt-1 text-sm text-mute">{body}</p>}{action && <div className="mt-4">{action}</div>}</div>;
}
export function Field({ label, children }: { label: string; children: React.ReactNode }) { return <label className="block"><span className="label">{label}</span>{children}</label>; }
export function SimNotice({ children }: { children?: React.ReactNode }) {
  return <div className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-2 text-sm text-navy-700">{children || "Demo data: these flights and prices are simulated for demonstration. They are not real offers and cannot be booked as real tickets."}</div>;
}
