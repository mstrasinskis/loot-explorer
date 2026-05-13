import React from 'react';
import type { Item } from '../../../db';
import { type ItemColor, normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor';
import ItemMaterialIcon from '../../inventory/ItemMaterialIcon';
import { DashboardLabel } from './DashboardText';

type ItemColorsMaterialsCardProps = {
  items: Item[];
};

const OTHER_COLOR = '#cbd5e1';
const BAR_HEIGHT = 28;
const GAP = 4;
const MATERIAL_THRESHOLD = 0.1; // combine materials below 10% into "other"

// Opacity range: most common = 1.0, least common = 0.5
const MIN_OPACITY = 0.5;

type Segment = { key: string; count: number; pct: number };

function useColorSegments(items: Item[]): Segment[] {
  return React.useMemo(() => {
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
}

type MaterialSegment = Segment & { isOther: boolean };

function useMaterialSegments(items: Item[]): MaterialSegment[] {
  return React.useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      if (item.material) counts.set(item.material, (counts.get(item.material) ?? 0) + 1);
    }
    const sorted = Array.from(counts.entries())
      .filter(([, n]) => n > 0)
      .sort((a, b) => b[1] - a[1]);
    const total = sorted.reduce((s, [, n]) => s + n, 0);
    if (total === 0) return [];

    const main: MaterialSegment[] = [];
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
}

// Map each segment's pct to an opacity in [MIN_OPACITY, 1], proportional to its rank.
function toOpacity(pct: number, maxPct: number): number {
  if (maxPct === 0) return 1;
  return MIN_OPACITY + (1 - MIN_OPACITY) * (pct / maxPct);
}

// Shared hover tooltip shown above a bar segment.
function HoverLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-popover px-1.5 py-0.5 text-[11px] font-medium text-popover-foreground shadow ring-1 ring-border opacity-0 transition-opacity group-hover/seg:opacity-100">
      {children}
    </div>
  );
}

const ItemColorsMaterialsCard: React.FC<ItemColorsMaterialsCardProps> = ({ items }) => {
  const colorSegments = useColorSegments(items);
  const materialSegments = useMaterialSegments(items);

  if (colorSegments.length === 0 && materialSegments.length === 0) return null;

  const maxMaterialPct = materialSegments[0]?.pct ?? 0;

  return (
    <div
      className="rounded-2xl border border-border bg-card p-4 shadow-sm"
      style={{ minWidth: 260 }}
    >
      {/* Colors bar */}
      {colorSegments.length > 0 && (
        <div className="mb-3">
          <DashboardLabel className="mt-0 mb-2 block">Colors</DashboardLabel>
          <div className="flex w-full" style={{ gap: GAP, height: BAR_HEIGHT, marginTop: 28 }}>
            {colorSegments.map(({ key, count, pct }) => (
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
      )}

      {/* Materials bar */}
      {materialSegments.length > 0 && (
        <div>
          <DashboardLabel className="mt-0 mb-2 block">Materials</DashboardLabel>
          <div className="flex w-full" style={{ gap: GAP, height: BAR_HEIGHT, marginTop: 28 }}>
            {materialSegments.map(({ key, count, pct, isOther }) => {
              const opacity = toOpacity(pct, maxMaterialPct);
              return (
                <div
                  key={key}
                  className="group/seg relative shrink-0 rounded"
                  style={{
                    flex: `${pct} 0 0`,
                    height: BAR_HEIGHT,
                    background: `rgba(0,0,0,${opacity})`,
                  }}
                >
                  {/* Icon centered in the segment */}
                  <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                    <ItemMaterialIcon material={isOther ? 'mixed' : key} size={14} color="white" />
                  </div>
                  <HoverLabel>
                    {isOther ? 'Other' : key} · {Math.round(pct * 100)}% ({count})
                  </HoverLabel>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};

export default ItemColorsMaterialsCard;
