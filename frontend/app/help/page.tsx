"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorBox, Field } from "@/components/ui";
export default function Help() {
  const [faq, setFaq] = useState<any[]>([]); const [f, setF] = useState({ email: "", category: "booking", subject: "", message: "", booking_reference: "" }); const [ok, setOk] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { api("/support/faq").then(setFaq).catch(() => {}); }, []);
  const send = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); setOk(""); try { const t = await api("/support/tickets", { body: { ...f, booking_reference: f.booking_reference || undefined } }); setOk(`Request #${t.id} received. We will reply by email. This does not confirm any refund or change.`); setF({ ...f, subject: "", message: "" }); } catch (x: any) { setErr(x.message); } };
  return (<div className="container-x grid gap-8 py-10 lg:grid-cols-2"><section><h1 className="mb-4 text-3xl font-semibold">Help centre</h1><div className="space-y-2">{faq.map((x) => <details key={x.id} className="card p-4"><summary className="cursor-pointer font-medium">{x.q}</summary><p className="mt-2 text-sm text-mute">{x.a}</p></details>)}</div></section>
    <form id="contact" onSubmit={send} className="card h-fit space-y-3 p-5"><h2 className="text-xl font-semibold">Contact support</h2>
      <Field label="Email"><input type="email" className="input" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
      <div className="grid gap-3 sm:grid-cols-2"><Field label="Topic"><select className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{["booking", "payment", "refund", "change", "technical", "feedback", "other"].map((c) => <option key={c}>{c}</option>)}</select></Field><Field label="Booking reference (optional)"><input className="input" value={f.booking_reference} onChange={(e) => setF({ ...f, booking_reference: e.target.value })} /></Field></div>
      <Field label="Subject"><input className="input" required minLength={3} value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} /></Field><Field label="Message"><textarea className="input" rows={5} required minLength={10} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} /></Field>
      {err && <ErrorBox msg={err} />}{ok && <p role="status" className="rounded-xl bg-ok-50 p-3 text-sm text-ok">{ok}</p>}<button className="btn-primary w-full">Send request</button></form></div>);
}
