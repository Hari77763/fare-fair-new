export const inr = (minor: number | null | undefined) => minor == null ? "—" : "₹" + Math.round(minor / 100).toLocaleString("en-IN");
export const dur = (m: number) => `${Math.floor(m / 60)}h ${m % 60}m`;
export const clock = (iso: string) => iso.slice(11, 16);
export const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
export const longDate = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
export const todayPlus = (n: number) => { const d = new Date(Date.now() + n * 864e5); return d.toISOString().slice(0, 10); };
export const stopsLabel = (n: number) => n === 0 ? "Non-stop" : `${n} stop${n > 1 ? "s" : ""}`;
