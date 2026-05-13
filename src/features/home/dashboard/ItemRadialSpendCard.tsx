import React from 'react';
import { Arc } from '@visx/shape';
import { Group } from '@visx/group';
import { scaleBand, scaleLog } from '@visx/scale';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import type { Item } from '../../../db';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';
import { DashboardLabel } from './DashboardText';

const VIEWBOX = 300;
const CX = VIEWBOX / 2;
const CY = VIEWBOX / 2;
const INNER_R = 25;
const OUTER_R = 90;
const MIN_BAR_HEIGHT = 8;
const LABEL_R = OUTER_R + 10;
const BAR_COLOR = 'var(--foreground)';
const MONTH_NAMES = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

type Entry = { key: string; label: string; total: number };
type Tooltip = { label: string; total: number; x: number; y: number };

type ItemRadialSpendCardProps = {
  items: Item[];
};

const ItemRadialSpendCard: React.FC<ItemRadialSpendCardProps> = ({ items }) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  const [selectedYear, setSelectedYear] = React.useState<number | null>(null);
  const [tooltip, setTooltip] = React.useState<Tooltip | null>(null);
  const cardRef = React.useRef<HTMLDivElement>(null);

  const data = React.useMemo((): Entry[] => {
    if (selectedYear === null) {
      const byYear = new Map<number, number>();
      for (const item of items) {
        if (!item.purchasePrice || !item.purchaseDate) continue;
        const year = new Date(item.purchaseDate).getFullYear();
        byYear.set(year, (byYear.get(year) ?? 0) + item.purchasePrice);
      }
      return Array.from(byYear.entries())
        .sort(([a], [b]) => a - b)
        .map(([year, total]) => ({ key: String(year), label: String(year), total }));
    } else {
      const byMonth = new Array(12).fill(0);
      for (const item of items) {
        if (!item.purchasePrice || !item.purchaseDate) continue;
        const d = new Date(item.purchaseDate);
        if (d.getFullYear() !== selectedYear) continue;
        byMonth[d.getMonth()] += item.purchasePrice;
      }
      return byMonth.map((total, i) => ({ key: String(i), label: MONTH_NAMES[i], total }));
    }
  }, [items, selectedYear]);

  if (data.length === 0 || data.every((d) => d.total === 0)) return null;

  const maxTotal = Math.max(...data.map((d) => d.total), 1);
  const TWO_PI = 2 * Math.PI;

  const angularScale = scaleBand({
    domain: data.map((d) => d.key),
    range: [0, TWO_PI],
    padding: 0.15,
  });

  const minTotal = Math.max(1, Math.min(...data.filter((d) => d.total > 0).map((d) => d.total)));
  const radialScale = scaleLog({
    domain: [minTotal, maxTotal],
    range: [INNER_R + MIN_BAR_HEIGHT, OUTER_R],
  });

  return (
    <div
      ref={cardRef}
      className="relative flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm select-none"
    >
      <div className="mb-1 flex items-center gap-2">
        {selectedYear !== null && (
          <button
            type="button"
            className="rounded p-0.5 text-muted-foreground transition-colors hover:text-foreground"
            onClick={() => {
              setSelectedYear(null);
              setTooltip(null);
            }}
          >
            <ArrowLeftIcon className="size-4" />
          </button>
        )}
        <DashboardLabel className="mt-0 flex-1 text-center">
          {selectedYear !== null ? `${selectedYear} by Month` : 'Spending by Year'}
        </DashboardLabel>
        {selectedYear !== null && <span className="w-5" />}
      </div>
      <div className="flex flex-1 items-center justify-center min-h-0">
        <svg
          aria-hidden="true"
          width="100%"
          height="100%"
          viewBox={`0 0 ${VIEWBOX} ${VIEWBOX}`}
          preserveAspectRatio="xMidYMid meet"
          onMouseLeave={() => setTooltip(null)}
        >
          <Group top={CY} left={CX}>
            {/* Baseline ring */}
            <circle r={INNER_R} fill="none" stroke="var(--border)" strokeWidth={1} />

            {data.map((entry) => {
              const startAngle = angularScale(entry.key) ?? 0;
              const endAngle = startAngle + angularScale.bandwidth();
              const midAngle = (startAngle + endAngle) / 2 - Math.PI / 2;
              const outerR = radialScale(entry.total);
              const lx = LABEL_R * Math.cos(midAngle);
              const ly = LABEL_R * Math.sin(midAngle);
              const anchor =
                Math.cos(midAngle) > 0.1 ? 'start' : Math.cos(midAngle) < -0.1 ? 'end' : 'middle';

              return (
                <g key={entry.key}>
                  <Arc
                    innerRadius={INNER_R}
                    outerRadius={entry.total > 0 ? outerR : INNER_R + 1}
                    startAngle={startAngle}
                    endAngle={endAngle}
                    fill={BAR_COLOR}
                    opacity={entry.total > 0 ? 0.85 : 0.15}
                    cornerRadius={2}
                    style={{
                      cursor: entry.total > 0 && selectedYear === null ? 'pointer' : 'default',
                    }}
                    onClick={() => {
                      if (selectedYear === null && entry.total > 0) {
                        setSelectedYear(Number(entry.key));
                        setTooltip(null);
                      }
                    }}
                    onMouseEnter={(e) => {
                      if (entry.total === 0) return;
                      const cardRect = cardRef.current?.getBoundingClientRect();
                      setTooltip({
                        label: entry.label,
                        total: entry.total,
                        x: e.clientX - cardRect.left,
                        y: e.clientY - cardRect.top,
                      });
                    }}
                  />
                  <text
                    x={lx}
                    y={ly}
                    textAnchor={anchor}
                    dominantBaseline="middle"
                    fontSize={9}
                    fill="var(--muted-foreground)"
                    style={{ pointerEvents: 'none' }}
                  >
                    {entry.label}
                  </text>
                </g>
              );
            })}
          </Group>
        </svg>
      </div>
      {tooltip && (
        <div
          className="pointer-events-none absolute z-10 grid gap-0.5 rounded-xl bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-lg ring-1 ring-foreground/5"
          style={{ left: tooltip.x + 10, top: tooltip.y - 44 }}
        >
          <span className="font-semibold">{tooltip.label}</span>
          <span className="font-mono text-muted-foreground">{formatUsdAsMoney(tooltip.total, rate)}</span>
        </div>
      )}
    </div>
  );
};

export default ItemRadialSpendCard;
