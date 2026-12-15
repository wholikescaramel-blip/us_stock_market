import Link from "next/link";
import { time } from "@/lib/fmt";

export function Shell({
  active,
  updated,
  children,
}: {
  active?: "karthik" | "family" | "anand";
  updated?: string | null;
  children: React.ReactNode;
}) {
  const stale = !updated || Date.now() - new Date(updated).getTime() > 1000 * 60 * 60 * 20;
  return (
    <div className={`page view-${active ?? "home"}`}>
    <div className="wrap">
      <header className="top">
        <Link href="/" className="brand" aria-label="Anchorline home">
          <span className="brand-mark">A</span>
          Anchorline
        </Link>
        <nav className="nav" aria-label="Views">
          <Link href="/karthik" className={active === "karthik" ? "on" : ""}>Karthik</Link>
          <Link href="/family" className={active === "family" ? "on" : ""}>Families</Link>
          <Link href="/anand" className={active === "anand" ? "on" : ""}>Mr Anand</Link>
        </nav>
        <div className="live">
          <span className={`dot ${stale ? "stale" : ""}`} />
          {updated ? `Updated ${time(updated)}` : "Waiting for first update"}
        </div>
      </header>
      {process.env.DEMO === "1" && (
        <div className="chip amber" style={{ marginBottom: 24 }}>Demo data for design preview. Not real trades.</div>
      )}
      {children}
      <footer className="foot small">
        <span>Paper trading on Alpaca. No real money. Not investment advice.</span>
        <span>Anchorline Capital · Coimbatore</span>
      </footer>
    </div>
    </div>
  );
}
