import type { TodayFunnel } from "@/lib/data";

/** "Today so far": how far the day's news got, and why nothing (or what) was bought. */
export function Today({ f }: { f: TodayFunnel }) {
  const steps: [string, number, string][] = [
    ["News read", f.read, "all sources"],
    ["Passed basic checks", f.read - f.ruledOut, "named a US stock at $5 or more"],
    ["Screened by AI", f.screened, `${f.waiting} still waiting`],
    ["Material", f.material, "a real company event"],
    ["Judged for a buy", f.judged, "full AI review"],
    ["Bought", f.bought, "each with a reason"],
  ];
  const calls = f.aiOk + f.aiFailed;
  const headline = f.bought
    ? `${f.bought} bought today. Every other idea failed one of the checks below.`
    : f.reasons.length
      ? "Nothing bought yet today. Every idea so far failed one of the checks below."
      : "Nothing bought yet today. No news has reached the buy decision so far.";

  return (
    <div className="card today">
      <p className="today-head">{headline}</p>
      <div className="steps">
        {steps.map(([k, v, s], i) => (
          <div className="step" key={k}>
            <div className="k">{k}</div>
            <div className="v">{v}</div>
            <div className="small">{s}</div>
            {i < steps.length - 1 && <span className="arrow" aria-hidden>→</span>}
          </div>
        ))}
      </div>
      {f.reasons.length > 0 && (
        <div className="why">
          <div className="k">Why ideas were not bought today</div>
          {f.reasons.map((r) => (
            <div className="why-row" key={r.why}><span>{r.why}</span><span className="num">{r.n}</span></div>
          ))}
        </div>
      )}
      {calls > 0 && f.aiFailed > f.aiOk / 2 && (
        <p className="small" style={{ marginTop: 12 }}>
          Google&apos;s free AI was busy or over its limit for {f.aiFailed} of {calls} calls today. News that
          could not be screened waits for the next run; nothing is bought without an AI review.
        </p>
      )}
    </div>
  );
}
