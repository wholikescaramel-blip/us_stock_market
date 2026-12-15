"use client";

import { useEffect, useState } from "react";

/** Counts up to a value on load. Always ends on the exact value, even if the browser skips animation frames. */
export function NumberTicker({ value, prefix = "$", digits = 0 }: { value: number; prefix?: string; digits?: number }) {
  const [shown, setShown] = useState(value);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setShown(value);
      return;
    }
    const from = value * 0.97;
    const t0 = performance.now();
    const dur = 1100;
    let raf = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / dur);
      const e = 1 - Math.pow(1 - k, 4);
      setShown(k >= 1 ? value : from + (value - from) * e);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    setShown(from);
    raf = requestAnimationFrame(step);
    // Safety net: background tabs may never run animation frames.
    const done = setTimeout(() => setShown(value), dur + 200);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(done);
      setShown(value);
    };
  }, [value]);

  const neg = shown < 0;
  const txt = Math.abs(shown).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return (
    <span aria-label={`${prefix}${value.toFixed(digits)}`}>
      {neg ? "−" : ""}
      {prefix}
      {txt}
    </span>
  );
}
