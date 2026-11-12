"use client";

import React, { useState } from "react";

interface ExpandableCardProps {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  defaultExpanded?: boolean;
  className?: string;
  badge?: React.ReactNode;
}

export function ExpandableCard({
  title,
  subtitle,
  icon,
  action,
  children,
  defaultExpanded = false,
  className = "",
  badge,
}: ExpandableCardProps) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded);

  return (
    <div
      className={`rounded-xl border border-[rgba(0,240,255,0.18)] bg-[rgba(11,23,44,0.75)] transition-all duration-200 overflow-hidden ${
        isExpanded ? "border-[rgba(0,240,255,0.4)] shadow-[0_0_20px_rgba(0,240,255,0.1)]" : "hover:border-[rgba(0,240,255,0.3)]"
      } ${className}`}
    >
      {/* Header bar */}
      <div
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex items-center justify-between p-4 cursor-pointer select-none hover:bg-[rgba(0,240,255,0.03)] transition-colors"
      >
        <div className="flex items-center space-x-3 min-w-0">
          {icon && (
            <div className="w-8 h-8 rounded-lg bg-[rgba(0,240,255,0.08)] border border-[rgba(0,240,255,0.25)] flex items-center justify-center flex-shrink-0 text-[var(--fusion-cyan)]">
              {icon}
            </div>
          )}
          <div className="min-w-0">
            <div className="flex items-center space-x-2">
              <span className="text-xs font-semibold text-text-primary tracking-wide truncate">
                {title}
              </span>
              {badge}
            </div>
            {subtitle && (
              <p className="text-[11px] text-text-muted mt-0.5 truncate max-w-md">
                {subtitle}
              </p>
            )}
          </div>
        </div>

        <div className="flex items-center space-x-3 flex-shrink-0 ml-3">
          {action && <div onClick={(e) => e.stopPropagation()}>{action}</div>}
          <button
            type="button"
            className="w-6 h-6 rounded flex items-center justify-center text-text-muted hover:text-text-primary transition-transform duration-200"
            style={{ transform: isExpanded ? "rotate(180deg)" : "rotate(0deg)" }}
            aria-label={isExpanded ? "Collapse card" : "Expand card"}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
        </div>
      </div>

      {/* Expandable content area */}
      {isExpanded && (
        <div className="p-4 pt-2 border-t border-[rgba(0,240,255,0.1)] bg-[rgba(7,18,36,0.6)] animate-fade-in text-xs text-text-secondary leading-relaxed">
          {children}
        </div>
      )}
    </div>
  );
}
export default ExpandableCard;

