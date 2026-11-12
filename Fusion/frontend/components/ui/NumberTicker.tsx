"use client";

import React, { useEffect, useRef, useState } from "react";

interface NumberTickerProps {
  value: number;
  direction?: "up" | "down";
  className?: string;
  delay?: number; // in seconds
  decimalPlaces?: number;
}

export function NumberTicker({
  value,
  direction = "up",
  delay = 0,
  className = "",
  decimalPlaces = 0,
}: NumberTickerProps) {
  const [displayValue, setDisplayValue] = useState(value);
  const prevValue = useRef(value);

  useEffect(() => {
    let startTimestamp: number | null = null;
    const duration = 800; // ms
    const startVal = prevValue.current;
    const targetVal = value;

    if (startVal === targetVal) return;

    let frameId: number;

    const step = (timestamp: number) => {
      if (!startTimestamp) startTimestamp = timestamp;
      const progress = Math.min((timestamp - startTimestamp) / duration, 1);
      // Ease out cubic
      const easedProgress = 1 - Math.pow(1 - progress, 3);
      const current = startVal + (targetVal - startVal) * easedProgress;

      setDisplayValue(current);

      if (progress < 1) {
        frameId = requestAnimationFrame(step);
      } else {
        prevValue.current = targetVal;
        setDisplayValue(targetVal);
      }
    };

    const timeout = setTimeout(() => {
      frameId = requestAnimationFrame(step);
    }, delay * 1000);

    return () => {
      clearTimeout(timeout);
      cancelAnimationFrame(frameId);
    };
  }, [value, delay]);

  return (
    <span className={`inline-block tabular-nums font-mono ${className}`}>
      {decimalPlaces > 0 ? displayValue.toFixed(decimalPlaces) : Math.round(displayValue).toLocaleString()}
    </span>
  );
}
export default NumberTicker;

