import Link from "next/link";
export default function Footer() {
  const col = (t: string, links: [string, string][]) => (
    <div><div className="mb-3 text-sm font-semibold text-white">{t}</div>
      <ul className="space-y-2">{links.map(([l, h]) => <li key={h}><Link href={h} className="text-sm text-slate-300 no-underline hover:text-white">{l}</Link></li>)}</ul></div>
  );
  return (
    <footer className="relative mt-16 bg-navy py-12 text-slate-300"><div aria-hidden className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-brand via-violet via-60% to-coral" />
      <div className="container-x grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
        <div><div className="font-display text-xl font-bold text-white">FareFair</div>
          <p className="mt-3 text-sm">We compare fares. We do not sell tickets on behalf of anyone, add a platform fee, or sell ranking.</p></div>
        {col("Product", [["Search flights", "/"], ["Explore", "/explore"], ["Price alerts", "/alerts"], ["Group trips", "/groups"], ["How it works", "/how-it-works"]])}
        {col("Support", [["Help centre", "/help"], ["Manage booking", "/manage"], ["Contact", "/help#contact"], ["Offers", "/offers"]])}
        {col("Legal", [["Terms", "/legal/terms"], ["Privacy", "/legal/privacy"], ["Refunds & cancellation", "/legal/refunds"], ["About", "/about"]])}
      </div>
      <div className="container-x mt-10 border-t border-white/10 pt-6 text-xs text-slate-400">
        Demo build: results labelled “Simulated” are generated for demonstration and cannot be booked as real tickets. © FareFair.
      </div>
    </footer>
  );
}
