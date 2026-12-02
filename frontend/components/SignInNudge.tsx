"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";

// First prompt after 90 s of browsing, then again every 4 minutes after the user closes it.
// The user can always dismiss it; it never blocks the page and never shows on the sign-in pages or to signed-in users.
const FIRST_MS = 90_000, REPEAT_MS = 240_000, KEY = "ff_nudge_next";

export default function SignInNudge() {
  const { user, ready } = useAuth(); const path = usePathname(); const [show, setShow] = useState(false); const timer = useRef<ReturnType<typeof setTimeout>>();
  const schedule = useCallback((ms: number) => {
    clearTimeout(timer.current);
    try { localStorage.setItem(KEY, String(Date.now() + ms)); } catch {}
    timer.current = setTimeout(() => setShow(true), ms);
  }, []);
  useEffect(() => {
    if (!ready || user) { setShow(false); clearTimeout(timer.current); return; }
    let due = FIRST_MS;
    try { const n = Number(localStorage.getItem(KEY)); if (n) due = Math.max(3000, n - Date.now()); } catch {}
    clearTimeout(timer.current); timer.current = setTimeout(() => setShow(true), due);
    return () => clearTimeout(timer.current);
  }, [ready, user]);
  const close = () => { setShow(false); schedule(REPEAT_MS); };
  if (!show || user || path.startsWith("/login") || path.startsWith("/auth")) return null;
  return (
    <div role="dialog" aria-label="Sign in to FareFair" className="fixed bottom-4 left-4 right-4 z-50 sm:left-auto sm:right-24 sm:w-[360px]">
      <div className="glass spot spot-glass fade-up relative overflow-hidden rounded-3xl p-5">
        <button onClick={close} aria-label="Dismiss" className="absolute right-3 top-3 grid h-8 w-8 place-items-center rounded-full text-mute transition hover:bg-white/60 hover:text-ink">✕</button>
        <div className="mb-1 text-lg font-semibold">Save your searches and price alerts</div>
        <p className="text-sm text-mute">Create a free account to get fare alerts, manage bookings and earn loyalty points. It takes a few seconds.</p>
        <div className="mt-4 flex gap-2">
          <Link href="/login?mode=register" onClick={() => setShow(false)} data-magnetic className="btn-primary shine flex-1 no-underline text-white">Create account</Link>
          <Link href="/login" onClick={() => setShow(false)} className="btn-ghost flex-1 no-underline">Sign in</Link>
        </div>
        <button onClick={close} className="mt-3 w-full text-center text-xs text-mute hover:text-ink">Not now</button>
      </div>
    </div>);
}
