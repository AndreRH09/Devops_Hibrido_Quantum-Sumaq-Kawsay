"use client";
import { useEffect, useRef, useState } from "react";

/** Cuenta hasta el valor nuevo en lugar de saltar. */
export default function Num({ value, digits = 0 }: { value: number; digits?: number }) {
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    const start = from.current, t0 = performance.now();
    const ms = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 500;
    let frame = requestAnimationFrame(function step(t) {
      const k = ms ? Math.min(1, Math.max(0, (t - t0) / ms)) : 1;
      from.current = start + (value - start) * (1 - (1 - k) ** 3);
      setShown(from.current);
      if (k < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{shown.toLocaleString("es-PE", { minimumFractionDigits: digits, maximumFractionDigits: digits })}</>;
}
