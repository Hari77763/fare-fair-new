"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { tokenStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function Callback() {
  const r = useRouter(); const { refresh } = useAuth(); const [err, setErr] = useState("");
  useEffect(() => {
    const t = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
    window.history.replaceState(null, "", window.location.pathname); // keep the token out of history
    if (!t) { setErr("Sign-in did not complete."); return; }
    tokenStore.set(t); refresh().then(() => r.replace("/dashboard"));
  }, [r, refresh]);
  return <div className="container-x grid min-h-[50vh] place-items-center">{err ? <p className="text-bad">{err} <a href="/login">Back to sign in</a></p> : <div className="flex items-center gap-3 text-mute"><span className="h-5 w-5 animate-spin rounded-full border-2 border-line border-t-brand" />Signing you in…</div>}</div>;
}
