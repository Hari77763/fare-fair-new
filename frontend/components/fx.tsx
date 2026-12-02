"use client";
import { useEffect, useRef } from "react";

/** Global cursor + scroll effects. One mounted instance; uses event delegation so any element can opt in with a class or data attribute:
 *  .spot / .spot-glass -> soft light follows the pointer; [data-magnetic] -> button leans toward the pointer; [data-depth] -> parallax in the hero. */
export default function Fx() {
  const glow = useRef<HTMLDivElement>(null); const bar = useRef<HTMLDivElement>(null); const ring = useRef<HTMLDivElement>(null); const dot = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches; let raf = 0; let mx = 0, my = 0; let rx = 0, ry = 0, ringRaf = 0, tiltEl: HTMLElement | null = null; const fine = window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;
    const ringLoop = () => { rx += (mx - rx) * 0.18; ry += (my - ry) * 0.18; if (ring.current) ring.current.style.transform = `translate(${rx}px, ${ry}px)`; ringRaf = requestAnimationFrame(ringLoop); };
    if (fine && !reduce) ringRaf = requestAnimationFrame(ringLoop);
    const onMove = (e: PointerEvent) => {
      mx = e.clientX; my = e.clientY;
      if (reduce) return;
      if (fine) { if (dot.current) { dot.current.style.transform = `translate(${mx}px, ${my}px)`; dot.current.style.opacity = "1"; } if (ring.current) { ring.current.style.opacity = "1"; ring.current.classList.toggle("hot", !!(e.target as HTMLElement)?.closest?.("a,button,[role=tab],input,select,label,.tilt")); } }
      const tt = (e.target as HTMLElement)?.closest?.(".tilt") as HTMLElement | null;
      if (tiltEl && tiltEl !== tt) { tiltEl.style.setProperty("--rx", "0deg"); tiltEl.style.setProperty("--ry", "0deg"); tiltEl = null; }
      if (tt && fine) { const r = tt.getBoundingClientRect(); tt.style.setProperty("--ry", `${(((mx - r.left) / r.width) - 0.5) * 9}deg`); tt.style.setProperty("--rx", `${-(((my - r.top) / r.height) - 0.5) * 9}deg`); tiltEl = tt; }
      if (!raf) raf = requestAnimationFrame(() => {
        raf = 0;
        if (glow.current) { glow.current.style.transform = `translate(${mx}px, ${my}px)`; glow.current.style.opacity = "1"; }
        const t = (e.target as HTMLElement)?.closest?.(".spot, .spot-glass") as HTMLElement | null;
        if (t) { const r = t.getBoundingClientRect(); t.style.setProperty("--mx", `${mx - r.left}px`); t.style.setProperty("--my", `${my - r.top}px`); }
        document.querySelectorAll<HTMLElement>("[data-magnetic]").forEach((m) => {
          const r = m.getBoundingClientRect(); const dx = mx - (r.left + r.width / 2), dy = my - (r.top + r.height / 2);
          const near = Math.hypot(dx, dy) < Math.max(r.width, 120);
          m.style.transform = near ? `translate(${dx * 0.12}px, ${dy * 0.18}px)` : "";
        });
        const w = window.innerWidth / 2, h = window.innerHeight / 2;
        document.querySelectorAll<HTMLElement>("[data-depth]").forEach((d) => {
          const k = Number(d.dataset.depth || 0); d.style.transform = `translate(${((mx - w) / w) * k}px, ${((my - h) / h) * k}px)`;
        });
      });
    };
    const onLeave = () => { if (glow.current) glow.current.style.opacity = "0"; if (ring.current) ring.current.style.opacity = "0"; if (dot.current) dot.current.style.opacity = "0"; };
    const onDown = (e: PointerEvent) => { const b = (e.target as HTMLElement)?.closest?.(".btn") as HTMLElement | null; if (!b || reduce) return; const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height) * 2, sp = document.createElement("span"); sp.className = "ripple"; sp.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`; b.appendChild(sp); setTimeout(() => sp.remove(), 650); };
    window.addEventListener("pointerdown", onDown);
    const onScroll = () => { const max = document.documentElement.scrollHeight - window.innerHeight; bar.current?.style.setProperty("--p", String(max > 0 ? window.scrollY / max : 0)); };
    window.addEventListener("pointermove", onMove, { passive: true }); document.addEventListener("pointerleave", onLeave);
    window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
    return () => { window.removeEventListener("pointermove", onMove); document.removeEventListener("pointerleave", onLeave); window.removeEventListener("scroll", onScroll); window.removeEventListener("pointerdown", onDown); cancelAnimationFrame(raf); cancelAnimationFrame(ringRaf); };
  }, []);
  return (<><div ref={bar} className="scroll-progress" aria-hidden /><div ref={glow} className="cursor-glow" aria-hidden /><div ref={ring} className="cursor-ring" aria-hidden /><div ref={dot} className="cursor-dot" aria-hidden /></>);
}
