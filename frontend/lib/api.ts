export class ApiError extends Error { status: number; constructor(m: string, s: number) { super(m); this.status = s; } }
export const tokenStore = {
  get: () => { try { return localStorage.getItem("ff_token"); } catch { return null; } },
  set: (t: string | null) => { try { t ? localStorage.setItem("ff_token", t) : localStorage.removeItem("ff_token"); } catch {} },
};
export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  const t = tokenStore.get();
  if (t) headers.authorization = `Bearer ${t}`;
  const res = await fetch(`/api${path}`, { method: opts.method || (opts.body ? "POST" : "GET"), headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x: any) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join("; ") : d?.message || "Something went wrong";
    throw new ApiError(msg, res.status);
  }
  return data as T;
}
