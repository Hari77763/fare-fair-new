"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ErrorBox, Field } from "@/components/ui";
import { api } from "@/lib/api";
export default function Manage() {
  const r = useRouter(); const [ref, setRef] = useState(""); const [email, setEmail] = useState(""); const [err, setErr] = useState("");
  const go = async (e: React.FormEvent) => { e.preventDefault(); setErr(""); try { await api("/bookings/lookup", { body: { reference: ref.trim().toUpperCase(), email } }); r.push(`/booking/${ref.trim().toUpperCase()}?email=${encodeURIComponent(email)}`); } catch (x: any) { setErr(x.message); } };
  return (<div className="container-x max-w-md py-12"><h1 className="mb-2 text-3xl font-semibold">Manage your booking</h1><p className="mb-6 text-mute">Enter your booking reference and the email used when booking. Signed-in users can find bookings in their account.</p>
    <form onSubmit={go} className="card space-y-4 p-5"><Field label="Booking reference"><input className="input uppercase" value={ref} onChange={(e) => setRef(e.target.value)} required /></Field><Field label="Contact email"><input type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>{err && <ErrorBox msg={err} />}<button className="btn-primary w-full">Find booking</button></form></div>);
}
