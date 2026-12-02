"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
export default function Chatbot() {
  const [open, setOpen] = useState(false); const [q, setQ] = useState(""); const [hide, setHide] = useState(false);
  useEffect(() => { if (window.innerWidth < 1024) setHide(true); let y = window.scrollY; const f = () => { const d = window.scrollY - y; if (Math.abs(d) > 8) { setHide(d > 0 && window.scrollY > 120 && window.innerWidth < 1024); y = window.scrollY; } }; window.addEventListener("scroll", f, { passive: true }); return () => window.removeEventListener("scroll", f); }, []);
  const [log, setLog] = useState<{ who: "me" | "bot"; text: string; escalate?: boolean }[]>([{ who: "bot", text: "Hi, I answer questions about fares, refunds and how FareFair works. I can’t make bookings or promise refunds." }]);
  const send = async (e: React.FormEvent) => { e.preventDefault(); const t = q.trim(); if (!t) return; setQ(""); setLog((l) => [...l, { who: "me", text: t }]);
    try { const r = await api("/support/chat", { body: { message: t } }); setLog((l) => [...l, { who: "bot", text: r.reply, escalate: r.escalate }]); } catch (x: any) { setLog((l) => [...l, { who: "bot", text: x.message }]); } };
  return (<div className={`fixed bottom-4 right-4 z-40 transition-all duration-300 print:hidden ${hide && !open ? "pointer-events-none translate-y-20 opacity-0" : ""}`}>
    {open && <div className="card mb-3 flex h-96 w-80 flex-col" role="dialog" aria-label="Help chat"><div className="flex items-center justify-between border-b border-line p-3 font-semibold">Help<button onClick={() => setOpen(false)} aria-label="Close">✕</button></div>
      <div className="flex-1 space-y-2 overflow-auto p-3 text-sm">{log.map((m, i) => <div key={i} className={m.who === "me" ? "text-right" : ""}><span className={`inline-block max-w-[85%] rounded-2xl px-3 py-2 ${m.who === "me" ? "bg-brand text-white" : "bg-mist"}`}>{m.text}</span>{m.escalate && <div className="mt-1"><Link href="/help#contact" className="text-xs">Contact support</Link></div>}</div>)}</div>
      <form onSubmit={send} className="flex gap-2 border-t border-line p-2"><input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask a question" maxLength={500} /><button className="btn-primary">Send</button></form></div>}
    <button className="btn-primary h-12 w-12 !rounded-full !p-0 text-lg shadow-lg shadow-violet/30 max-lg:h-11 max-lg:w-11" aria-label="Open help chat" onClick={() => setOpen(!open)}>?</button></div>);
}
