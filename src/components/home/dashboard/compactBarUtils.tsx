import type React from 'react';

export const BAR_HEIGHT = 28;
export const BAR_GAP = 4;
export const MIN_OPACITY = 0.5;

export function toOpacity(pct: number, maxPct: number): number {
  if (maxPct === 0) return 1;
  return MIN_OPACITY + (1 - MIN_OPACITY) * (pct / maxPct);
}

export function HoverLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-popover px-1.5 py-0.5 text-[11px] font-medium text-popover-foreground shadow ring-1 ring-border opacity-0 transition-opacity group-hover/seg:opacity-100">
      {children}
    </div>
  );
}
