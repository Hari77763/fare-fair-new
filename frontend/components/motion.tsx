"use client";
import { useEffect, useRef, useState } from "react";
import { inr } from "@/lib/format";

/** Fades content up the first time it scrolls into view. */
export function Reveal({ children, delay = 0, className = "" }: { children: React.ReactNode; delay?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null); const [on, setOn] = useState(false);
  useEffect(() => {
    const el = ref.current; if (!el) return;
    if (typeof IntersectionObserver === "undefined") { setOn(true); return; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setOn(true); io.disconnect(); } }, { threshold: 0.12 });
    io.observe(el); return () => io.disconnect();
  }, []);
  return <div ref={ref} style={{ ["--d" as any]: `${delay}ms` }} className={`reveal ${on ? "in" : ""} ${className}`}>{children}</div>;
}

/** Animates a rupee amount (minor units) from its previous value to the new one. */
export function Price({ minor, className = "" }: { minor: number | null | undefined; className?: string }) {
  const [shown, setShown] = useState<number | null | undefined>(minor); const prev = useRef<number | null | undefined>(minor);
  useEffect(() => {
    if (minor == null || prev.current == null || prev.current === minor || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setShown(minor); prev.current = minor; return; }
    const from = prev.current, to = minor, t0 = performance.now(); let raf = 0;
    const tick = (t: number) => { const k = Math.min(1, (t - t0) / 600), e = 1 - Math.pow(1 - k, 3); setShown(Math.round(from + (to - from) * e)); if (k < 1) raf = requestAnimationFrame(tick); else prev.current = to; };
    raf = requestAnimationFrame(tick); return () => cancelAnimationFrame(raf);
  }, [minor]);
  return <span className={className}>{inr(shown)}</span>;
}

/** Decorative floating plane for the hero. */
export function HeroPlane() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <div data-depth="24" className="absolute right-[8%] top-10 hidden md:block"><svg className="h-28 w-28 text-white/25" style={{ animation: "float-y 6s ease-in-out infinite" }} viewBox="0 0 24 24" fill="currentColor"><path d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z" /></svg></div>
      <div className="absolute left-0 top-[58%] h-px w-1/3 bg-gradient-to-r from-transparent via-white/40 to-transparent" style={{ animation: "drift 7s linear infinite" }} />
      <div className="absolute left-0 top-[34%] h-px w-1/4 bg-gradient-to-r from-transparent via-white/25 to-transparent" style={{ animation: "drift 11s linear infinite 2s" }} />
    </div>
  );
}
