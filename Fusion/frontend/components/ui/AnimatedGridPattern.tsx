"use client";

import React, { useId } from "react";

interface AnimatedGridPatternProps {
  width?: number;
  height?: number;
  x?: number;
  y?: number;
  strokeDasharray?: any;
  numSquares?: number;
  className?: string;
  maxOpacity?: number;
  duration?: number;
  repeatDelay?: number;
}

export function AnimatedGridPattern({
  width = 40,
  height = 40,
  x = -1,
  y = -1,
  strokeDasharray = "2 4",
  className = "",
  maxOpacity = 0.08,
}: AnimatedGridPatternProps) {
  const id = useId();

  return (
    <svg
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 h-full w-full fill-gray-400/5 stroke-cyan-400/20 ${className}`}
    >
      <defs>
        <pattern
          id={id}
          width={width}
          height={height}
          patternUnits="userSpaceOnUse"
          x={x}
          y={y}
        >
          <path
            d={`M.5 ${height}V.5H${width}`}
            fill="none"
            stroke="currentColor"
            strokeDasharray={strokeDasharray}
            strokeWidth="0.8"
          />
        </pattern>
        {/* Subtle radial center mask for vignette */}
        <radialGradient id={`${id}-mask`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#000" stopOpacity={maxOpacity * 1.5} />
          <stop offset="60%" stopColor="#000" stopOpacity={maxOpacity} />
          <stop offset="100%" stopColor="#000" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="100%" height="100%" strokeWidth={0} fill={`url(#${id})`} />
      {/* Decorative accent grid points */}
      <g className="opacity-40">
        <circle cx="20%" cy="30%" r="1.5" className="fill-cyan-400 animate-pulse" />
        <circle cx="75%" cy="25%" r="1.5" className="fill-sky-400 animate-ping" style={{ animationDuration: "4s" }} />
        <circle cx="45%" cy="75%" r="1.5" className="fill-cyan-300 animate-pulse" style={{ animationDuration: "3s" }} />
        <circle cx="85%" cy="65%" r="1.5" className="fill-teal-300 animate-pulse" style={{ animationDuration: "5s" }} />
      </g>
    </svg>
  );
}
export default AnimatedGridPattern;

