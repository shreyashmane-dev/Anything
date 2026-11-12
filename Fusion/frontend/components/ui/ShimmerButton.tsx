"use client";

import React from "react";

interface ShimmerButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  shimmerColor?: string;
  shimmerSize?: string;
  borderRadius?: string;
  shimmerDuration?: string;
  background?: string;
  className?: string;
  children?: React.ReactNode;
  variant?: "primary" | "secondary" | "danger" | "ghost";
}

export function ShimmerButton({
  shimmerColor = "rgba(0, 240, 255, 0.4)",
  shimmerSize = "0.08em",
  shimmerDuration = "2.5s",
  borderRadius = "10px",
  background = "rgba(7, 18, 36, 0.9)",
  className = "",
  children,
  variant = "primary",
  disabled = false,
  ...props
}: ShimmerButtonProps) {
  const variantStyles = {
    primary:
      "border border-[rgba(0,240,255,0.4)] text-[var(--fusion-cyan)] shadow-[0_0_15px_rgba(0,240,255,0.18)] hover:shadow-[0_0_22px_rgba(0,240,255,0.35)] hover:border-[var(--fusion-cyan)]",
    secondary:
      "border border-[rgba(0,240,255,0.2)] text-text-primary hover:border-[rgba(0,240,255,0.4)] hover:bg-[rgba(11,23,44,0.9)]",
    danger:
      "border border-rose-500/40 text-rose-400 shadow-[0_0_15px_rgba(244,63,94,0.18)] hover:shadow-[0_0_22px_rgba(244,63,94,0.35)] hover:border-rose-400",
    ghost:
      "border border-transparent text-text-muted hover:text-text-primary hover:bg-[rgba(0,240,255,0.06)]",
  }[variant];

  return (
    <button
      style={
        {
          borderRadius,
        } as React.CSSProperties
      }
      disabled={disabled}
      className={`group relative isolate inline-flex items-center justify-center overflow-hidden px-4 py-2 text-xs font-semibold tracking-wide transition-all duration-200 active:scale-[0.98] disabled:opacity-40 disabled:cursor-not-allowed ${variantStyles} ${className}`}
      {...props}
    >
      {/* Background container */}
      <span
        className="absolute inset-0 -z-20"
        style={{
          background,
          borderRadius,
        }}
      />

      {/* Shimmer light sweep */}
      {!disabled && (
        <span
          className="absolute inset-0 -z-10 translate-x-[-100%] group-hover:animate-shimmer-sweep"
          style={{
            background: `linear-gradient(90deg, transparent 0%, ${shimmerColor} 50%, transparent 100%)`,
          }}
        />
      )}

      {/* Button content */}
      <span className="relative z-10 flex items-center gap-2">{children}</span>
    </button>
  );
}
export default ShimmerButton;

