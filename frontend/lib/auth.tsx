"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, tokenStore } from "./api";
export type User = { id: number; email: string; name: string; role: string; loyalty_points: number; tier: string; phone?: string | null; preferences?: any; mfa_enabled?: boolean };
const Ctx = createContext<{ user: User | null; ready: boolean; login: (t: string, u: User) => void; logout: () => void; refresh: () => Promise<void> }>(null as any);
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const refresh = useCallback(async () => {
    if (!tokenStore.get()) { setUser(null); setReady(true); return; }
    try { setUser(await api("/me")); } catch { tokenStore.set(null); setUser(null); }
    setReady(true);
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  return <Ctx.Provider value={{ user, ready, refresh, login: (t, u) => { tokenStore.set(t); setUser(u); }, logout: () => { tokenStore.set(null); setUser(null); } }}>{children}</Ctx.Provider>;
}
export const useAuth = () => useContext(Ctx);
