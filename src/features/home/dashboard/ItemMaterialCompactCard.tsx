import React from 'react';
import type { Item } from '../../../db';
import ItemMaterialIcon from '../../inventory/ItemMaterialIcon';
import { DashboardLabel } from './DashboardText';
import { BAR_HEIGHT, BAR_GAP, toOpacity, HoverLabel } from './compactBarUtils';

const MATERIAL_THRESHOLD = 0.1;

type Segment = { key: string; count: number; pct: number; isOther: boolean };

type ItemMaterialCompactCardProps = {
  items: Item[];
};

const ItemMaterialCompactCard: React.FC<ItemMaterialCompactCardProps> = ({ items }) => {
  const segments = React.useMemo((): Segment[] => {
    const counts = new Map<string, number>();
    for (const item of items) {
      if (item.material) counts.set(item.material, (counts.get(item.material) ?? 0) + 1);
    }
    const sorted = Array.from(counts.entries())
      .filter(([, n]) => n > 0)
      .sort((a, b) => b[1] - a[1]);
    const total = sorted.reduce((s, [, n]) => s + n, 0);
    if (total === 0) return [];

    const main: Segment[] = [];
    let otherCount = 0;
    for (const [material, count] of sorted) {
      if (count / total >= MATERIAL_THRESHOLD) {
        main.push({ key: material, count, pct: count / total, isOther: false });
      } else {
        otherCount += count;
      }
    }
    if (otherCount > 0) {
      main.push({ key: 'other', count: otherCount, pct: otherCount / total, isOther: true });
    }
    return main;
  }, [items]);

  if (segments.length === 0) return null;

  const maxPct = segments[0]?.pct ?? 0;

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-2 block">Materials</DashboardLabel>
      <div className="flex flex-1 items-center">
        <div className="flex w-full" style={{ gap: BAR_GAP, height: BAR_HEIGHT }}>
          {segments.map(({ key, count, pct, isOther }) => (
            <div
              key={key}
              className="group/seg relative shrink-0 rounded"
              style={{
                flex: `${pct} 0 0`,
                height: BAR_HEIGHT,
                background: `color-mix(in srgb, var(--foreground) ${Math.round(toOpacity(pct, maxPct) * 100)}%, transparent)`,
              }}
            >
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <ItemMaterialIcon
                  material={isOther ? 'mixed' : key}
                  size={14}
                  color="var(--background)"
                />
              </div>
              <HoverLabel>
                {isOther ? 'Other' : key} · {Math.round(pct * 100)}% ({count})
              </HoverLabel>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default ItemMaterialCompactCard;
