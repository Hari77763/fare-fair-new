const COUPONS: [string, string, string][] = [["WELCOME5", "5% off your first booking", "bg-violet-50 text-violet"], ["FLY500", "Flat ₹500 off", "bg-coral-50 text-coral"], ["STUDENT10", "10% off for students", "bg-teal-50 text-teal"], ["AMDDEL150", "₹150 off Ahmedabad to Delhi", "bg-amber-50 text-amber"]];
export default function Page() {
  return (<div className="container-x py-12"><div className="max-w-3xl"><h1 className="text-3xl font-bold">Offers</h1>
    <p className="mt-2 text-mute">Coupons are applied at checkout and checked against the route, fare and your account. Try these in the demo. Discounts never change which seller is ranked first.</p></div>
    <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{COUPONS.map(([c, d, t]) => <div key={c} className="card lift tilt spot p-5"><span className={`chip font-mono ${t}`}>{c}</span><p className="mt-3 text-sm text-mute">{d}</p></div>)}</div></div>);
}
