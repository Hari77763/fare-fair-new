"use client";
import { Suspense, useEffect, useState } from "react";
import { Social } from "@/components/Social";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorBox, Field } from "@/components/ui";

function Inner() {
  const sp = useSearchParams(); const r = useRouter(); const { login } = useAuth();
  const [mode, setMode] = useState(sp.get("mode") || "login"); const [f, setF] = useState({ email: "", password: "", name: "", phone: "", mfa: "", otp: "", referral: "", token: "" });
  const [err, setErr] = useState(""); const [info, setInfo] = useState(""); const [needMfa, setNeedMfa] = useState(false); const [otpSent, setOtpSent] = useState(false); const [busy, setBusy] = useState(false);
  const set = (k: string, v: string) => setF((p) => ({ ...p, [k]: v }));
  const done = (d: any) => { login(d.token, d.user); r.push("/dashboard"); };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(""); setInfo(""); setBusy(true);
    try {
      if (mode === "login") { try { done(await api("/auth/login", { body: { email: f.email, password: f.password, mfa_code: f.mfa || undefined } })); } catch (x: any) { if (/code|mfa|verification/i.test(x.message) && x.status !== 401) setNeedMfa(true); else if (/two-factor|authenticator/i.test(x.message)) setNeedMfa(true); throw x; } }
      else if (mode === "register") done(await api("/auth/register", { body: { email: f.email, password: f.password, name: f.name, phone: f.phone || undefined, referral_code: f.referral || undefined } }));
      else if (mode === "forgot") { const d = await api("/auth/password/forgot", { body: { email: f.email } }); setInfo(d.message || "If that email exists, a reset link has been sent."); if (d.dev_token) { set("token", d.dev_token); setMode("reset"); } }
      else if (mode === "reset") { await api("/auth/password/reset", { body: { token: f.token, new_password: f.password } }); setInfo("Password updated. You can sign in now."); setMode("login"); }
      else if (mode === "otp") {
        if (!otpSent) { const d = await api("/auth/otp/request", { body: { phone: f.phone } }); setOtpSent(true); setInfo(d.dev_otp ? `Development mode: your code is ${d.dev_otp}` : "We sent a 6-digit code by SMS."); }
        else done(await api("/auth/otp/verify", { body: { phone: f.phone, otp: f.otp, name: f.name || undefined } }));
      }
    } catch (x: any) { setErr(x.message); }
    setBusy(false);
  };
  const title = { login: "Welcome back", register: "Create your account", forgot: "Reset password", reset: "Choose a new password", otp: "Sign in with mobile OTP" }[mode as string];
  return (
    <div className="container-x max-w-md py-12"><h1 className="fade-up mb-5 text-3xl font-semibold">{title}</h1>
      {(mode === "login" || mode === "register") && <Social mode={mode} initialError={sp.get("error")} />}
      <form onSubmit={submit} className="glass spot spot-glass fade-up space-y-4 rounded-3xl p-5">
        {mode === "register" && <Field label="Full name"><input className="input" value={f.name} onChange={(e) => set("name", e.target.value)} required /></Field>}
        {mode !== "otp" && mode !== "reset" && <Field label="Email"><input type="email" className="input" value={f.email} onChange={(e) => set("email", e.target.value)} required autoComplete="email" /></Field>}
        {(mode === "login" || mode === "register" || mode === "reset") && <Field label={mode === "reset" ? "New password" : "Password"}><input type="password" className="input" value={f.password} onChange={(e) => set("password", e.target.value)} required minLength={8} autoComplete={mode === "login" ? "current-password" : "new-password"} /></Field>}
        {mode === "reset" && <Field label="Reset token"><input className="input" value={f.token} onChange={(e) => set("token", e.target.value)} required /></Field>}
        {mode === "register" && <><Field label="Mobile (optional)"><input className="input" placeholder="+919876543210" value={f.phone} onChange={(e) => set("phone", e.target.value)} /></Field><Field label="Referral code (optional)"><input className="input" value={f.referral} onChange={(e) => set("referral", e.target.value)} /></Field></>}
        {mode === "login" && needMfa && <Field label="Authenticator code"><input className="input" inputMode="numeric" maxLength={6} value={f.mfa} onChange={(e) => set("mfa", e.target.value)} /></Field>}
        {mode === "otp" && <><Field label="Mobile number"><input className="input" placeholder="+919876543210" value={f.phone} onChange={(e) => set("phone", e.target.value)} required /></Field>{otpSent && <Field label="6-digit code"><input className="input" inputMode="numeric" maxLength={6} value={f.otp} onChange={(e) => set("otp", e.target.value)} required /></Field>}</>}
        {err && <ErrorBox msg={err} />}{info && <p role="status" className="rounded-xl bg-ok-50 p-3 text-sm text-ok">{info}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : mode === "register" ? "Create account" : mode === "otp" ? (otpSent ? "Verify and sign in" : "Send code") : mode === "forgot" ? "Send reset link" : "Update password"}</button>
        <div className="flex flex-wrap justify-between gap-2 text-sm">
          {mode !== "login" ? <button type="button" className="text-brand" onClick={() => setMode("login")}>Back to sign in</button> : <button type="button" className="text-brand" onClick={() => setMode("register")}>Create account</button>}
          {mode === "login" && <><button type="button" className="text-brand" onClick={() => setMode("otp")}>Use mobile OTP</button><button type="button" className="text-brand" onClick={() => setMode("forgot")}>Forgot password?</button></>}</div>
      </form>
      <p className="mt-4 text-center text-xs text-mute">By continuing you agree to our <a href="/legal/terms">Terms</a> and <a href="/legal/privacy">Privacy policy</a>.</p>
    </div>
  );
}
export default function Page() { return <Suspense fallback={null}><Inner /></Suspense>; }
