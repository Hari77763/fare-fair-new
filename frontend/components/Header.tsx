"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";

const nav = [["Flights", "/"], ["Explore", "/explore"], ["Fare calendar", "/calendar"], ["Price alerts", "/alerts"], ["Fare trends", "/trends"], ["Track flight", "/tracker"], ["Manage booking", "/manage"]];

export default function Header() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false); const [scrolled, setScrolled] = useState(false); const path = usePathname();
  useEffect(() => { const f = () => setScrolled(window.scrollY > 8); f(); window.addEventListener("scroll", f, { passive: true }); return () => window.removeEventListener("scroll", f); }, []);
  return (
    <header className={`sticky top-0 z-40 border-b border-white/50 transition-all duration-300 ${scrolled ? "glass shadow-card" : "bg-white/70 backdrop-blur-xl"}`}>
      <div className="container-x flex h-16 items-center justify-between gap-4">
        <Link href="/" className="group flex items-center gap-2 font-display text-xl font-bold text-navy no-underline">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand to-violet text-white shadow-md shadow-violet/30 transition-transform duration-300 group-hover:rotate-[-8deg] group-hover:scale-110">F</span>FareFair
        </Link>
        <nav className="hidden items-center gap-1 lg:flex">
          {nav.map(([l, h]) => <Link key={h} href={h} className={`relative rounded-lg px-3 py-2 text-sm font-medium no-underline transition-colors hover:bg-mist hover:text-ink ${(h === "/" ? path === "/" : path.startsWith(h)) ? "text-brand after:absolute after:inset-x-3 after:bottom-0.5 after:h-0.5 after:rounded after:bg-brand" : "text-mute"}`}>{l}</Link>)}
        </nav>
        <div className="hidden items-center gap-2 lg:flex">
          {user ? (<>
            {(user.role === "admin" || user.role === "support") && <Link href="/admin" className="btn-ghost no-underline">Admin</Link>}
            <Link href="/dashboard" className="btn-ghost no-underline">{user.name.split(" ")[0]} · {user.tier}</Link>
            <button className="btn-ghost" onClick={logout}>Sign out</button>
          </>) : (<>
            <Link href="/login" className="btn-ghost no-underline">Sign in</Link>
            <Link href="/login?mode=register" data-magnetic className="btn-primary shine no-underline text-white">Create account</Link>
          </>)}
        </div>
        <button className="btn-ghost lg:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>☰</button>
      </div>
      {open && (
        <div className="border-t border-line bg-white p-4 lg:hidden">
          <div className="grid gap-1">
            {nav.map(([l, h]) => <Link key={h} href={h} onClick={() => setOpen(false)} className="rounded-lg px-3 py-2 text-ink no-underline hover:bg-mist">{l}</Link>)}
            <Link href={user ? "/dashboard" : "/login"} onClick={() => setOpen(false)} className="rounded-lg px-3 py-2 font-semibold text-ink no-underline">{user ? "My account" : "Sign in"}</Link>
          </div>
        </div>
      )}
    </header>
  );
}
