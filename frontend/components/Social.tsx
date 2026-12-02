"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const ICON: Record<string, React.ReactNode> = {
  google: <svg viewBox="0 0 24 24" className="h-5 w-5"><path fill="#4285F4" d="M23 12.3c0-.8-.1-1.5-.2-2.2H12v4.2h6.2a5.3 5.3 0 0 1-2.3 3.5v2.9h3.7c2.2-2 3.4-5 3.4-8.4z" /><path fill="#34A853" d="M12 23.5c3.1 0 5.7-1 7.6-2.8l-3.7-2.9c-1 .7-2.3 1.1-3.9 1.1-3 0-5.5-2-6.4-4.7H1.8v3A11.5 11.5 0 0 0 12 23.5z" /><path fill="#FBBC05" d="M5.6 14.2a6.9 6.9 0 0 1 0-4.4v-3H1.8a11.5 11.5 0 0 0 0 10.4l3.8-3z" /><path fill="#EA4335" d="M12 5.4c1.7 0 3.2.6 4.4 1.7l3.3-3.3A11.5 11.5 0 0 0 1.8 6.8l3.8 3C6.5 7.4 9 5.4 12 5.4z" /></svg>,
  microsoft: <svg viewBox="0 0 24 24" className="h-5 w-5"><path fill="#F25022" d="M2 2h9.5v9.5H2z" /><path fill="#7FBA00" d="M12.5 2H22v9.5h-9.5z" /><path fill="#00A4EF" d="M2 12.5h9.5V22H2z" /><path fill="#FFB900" d="M12.5 12.5H22V22h-9.5z" /></svg>,
  x: <svg viewBox="0 0 24 24" className="h-5 w-5"><path fill="currentColor" d="M18.2 2H21l-6.5 7.4L22 22h-6l-4.7-6.2L5.9 22H3l7-8L2.6 2h6.1l4.3 5.7L18.2 2zm-1 18h1.6L7.9 3.8H6.2L17.2 20z" /></svg>,
  apple: <svg viewBox="0 0 24 24" className="h-5 w-5"><path fill="currentColor" d="M16.4 12.6c0-2.3 1.9-3.4 2-3.5a4.3 4.3 0 0 0-3.4-1.8c-1.4-.2-2.8.9-3.5.9s-1.8-.8-3-.8a4.4 4.4 0 0 0-3.7 2.3c-1.6 2.8-.4 6.8 1.1 9 .8 1.1 1.7 2.3 2.8 2.2 1.1 0 1.6-.7 2.9-.7s1.7.7 2.9.7 2-1.1 2.7-2.2a9 9 0 0 0 1.2-2.5 3.9 3.9 0 0 1-2-3.4zM14.2 6a4 4 0 0 0 .9-2.9 4 4 0 0 0-2.6 1.4 3.7 3.7 0 0 0-.9 2.8A3.3 3.3 0 0 0 14.2 6z" /></svg>,
};
const LABEL: Record<string, string> = { google: "Google", microsoft: "Microsoft", x: "X", apple: "Apple" };

export function Social({ mode, initialError }: { mode: string; initialError?: string | null }) {
  const [p, setP] = useState<Record<string, boolean> | null>(null);
  const [note, setNote] = useState(initialError || "");
  useEffect(() => { api("/auth/providers").then(setP).catch(() => setP({})); }, []);
  const verb = mode === "register" ? "Sign up" : "Continue";
  return (
    <div className="fade-up mb-5" style={{ ["--d" as any]: "80ms" }}>
      <div className="grid grid-cols-2 gap-2.5">
        {["google", "microsoft", "x", "apple"].map((k) => {
          const on = !!p?.[k];
          return (
            <button key={k} type="button" data-magnetic disabled={!p}
              onClick={() => { if (on) window.location.href = `/api/auth/oauth/${k}/start?mode=${mode}`; else setNote(k === "apple" ? "Apple sign-in is coming soon." : `${LABEL[k]} sign-in isn't set up on this server yet. Use email for now.`); }}
              className={`glass spot spot-glass flex items-center justify-center gap-2 rounded-2xl px-3 py-2.5 text-sm font-semibold text-ink transition active:scale-[.97] ${on ? "" : "opacity-60"}`}>
              {ICON[k]}<span>{verb} with {LABEL[k]}</span>
            </button>);
        })}
      </div>
      {note && <p role="status" className="mt-3 rounded-xl bg-warn-50 p-3 text-sm text-warn">{note}</p>}
      <div className="my-5 flex items-center gap-3 text-xs text-mute"><span className="h-px flex-1 bg-line" />or use email<span className="h-px flex-1 bg-line" /></div>
    </div>);
}
