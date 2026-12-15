"use client";

import { useEffect, useRef, useState } from "react";

/** Counts up to a value once on load (respects reduced motion). */
export function NumberTicker({ value, prefix = "$", digits = 0 }: { value: number; prefix?: string; digits?: number }) {
  const [shown, setShown] = useState(value);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const from = value * 0.97;
    const t0 = performance.now();
    const dur = 1100;
    let raf = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / dur);
      const e = 1 - Math.pow(1 - k, 4);
      setShown(from + (value - from) * e);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    setShown(from);
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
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
