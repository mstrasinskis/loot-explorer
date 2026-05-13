import React from 'react';
import type { Item } from '../../../db';
import { type ItemColor, normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor';
import { DashboardLabel } from './DashboardText';
import { BAR_HEIGHT, BAR_GAP, HoverLabel } from './compactBarUtils';

const OTHER_COLOR = '#cbd5e1';

type ItemColorCompactCardProps = {
  items: Item[];
};

const ItemColorCompactCard: React.FC<ItemColorCompactCardProps> = ({ items }) => {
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
    return sorted.map(([color, count]) => ({ key: color, count, pct: count / total }));
  }, [items]);

  if (segments.length === 0) return null;

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-2 block">Colors</DashboardLabel>
      <div className="flex flex-1 items-center">
        <div className="flex w-full" style={{ gap: BAR_GAP, height: BAR_HEIGHT }}>
          {segments.map(({ key, count, pct }) => (
            <div
              key={key}
              className="group/seg relative shrink-0 rounded"
              style={{
                flex: `${pct} 0 0`,
                background: ITEM_COLOR_HEX[key as ItemColor] ?? OTHER_COLOR,
                height: BAR_HEIGHT,
              }}
            >
              <HoverLabel>
                {key} · {Math.round(pct * 100)}% ({count})
              </HoverLabel>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default ItemColorCompactCard;
