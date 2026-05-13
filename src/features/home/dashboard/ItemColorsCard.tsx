import React from 'react';
import type { Item } from '../../../db';
import { type ItemColor, normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor';
import { DashboardLabel } from './DashboardText';

type ItemColorsCardProps = {
  items: Item[];
};

const OTHER_COLOR = '#cbd5e1';
const BAR_HEIGHT = 28;
const GAP = 4;

const ItemColorsCard: React.FC<ItemColorsCardProps> = ({ items }) => {
  const segments = React.useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      const color = normalizeItemColor(item.color);
      counts.set(color, (counts.get(color) ?? 0) + 1);
    }
    const sorted = Array.from(counts.entries())
      .filter(([, n]) => n > 0)
      .sort((a, b) => b[1] - a[1]);
    const total = sorted.reduce((s, [, n]) => s + n, 0);
    if (total === 0) return [];
    return sorted.map(([color, count]) => ({
      color,
      count,
      pct: count / total,
      hex: ITEM_COLOR_HEX[color as ItemColor] ?? OTHER_COLOR,
    }));
  }, [items]);

  if (segments.length === 0) return null;

  return (
    <div
      className="rounded-2xl border border-border bg-card p-4 shadow-sm"
      style={{ minWidth: 260 }}
    >
      <DashboardLabel className="mt-0 mb-3 block">Colors</DashboardLabel>
      <div className="flex w-full" style={{ gap: GAP, height: BAR_HEIGHT, marginTop: 28 }}>
        {segments.map(({ color, count, pct, hex }) => (
          <div
            key={color}
            title={`${color} · ${count}`}
            className="group/seg relative shrink-0 rounded"
            style={{ flex: `${pct} 0 0`, background: hex, height: BAR_HEIGHT }}
          >
            <div className="pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-popover px-1.5 py-0.5 text-[11px] font-medium text-popover-foreground shadow ring-1 ring-border opacity-0 transition-opacity group-hover/seg:opacity-100">
              {Math.round(pct * 100)}%
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default ItemColorsCard;
