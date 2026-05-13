import React from 'react';
import { Bar } from '@visx/shape';
import { Group } from '@visx/group';
import { AxisBottom, AxisLeft } from '@visx/axis';
import { scaleBand, scaleLinear } from '@visx/scale';
import { ChevronLeftIcon, ChevronRightIcon } from '@heroicons/react/24/outline';
import type { Item } from '../../../db';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';
import ItemAvatar from '../../inventory/ItemAvatar';
import { DashboardLabel } from './DashboardText';

const WIDTH = 300;
const HEIGHT = 190;
const MARGIN = { top: 20, right: 20, bottom: 24, left: 40 };
const WINDOW = 5;
const BAR_COLOR = 'hsl(var(--chart-1))';

type YearEntry = { year: string; total: number; topItem: Item };
type Tooltip = { total: number; topItem: Item; x: number; y: number };

type ItemSpendingByYearCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemSpendingByYearCard: React.FC<ItemSpendingByYearCardProps> = ({
  items,
  photoByItemId,
}) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  const [windowStart, setWindowStart] = React.useState<number | null>(null);
  const [tooltip, setTooltip] = React.useState<Tooltip | null>(null);
  const svgRef = React.useRef<SVGSVGElement>(null);

  const allData = React.useMemo((): YearEntry[] => {
    const byYear = new Map<number, { total: number; topItem: Item }>();
    for (const item of items) {
      if (!item.purchasePrice || !item.purchaseDate) continue;
      const year = new Date(item.purchaseDate).getFullYear();
      const prev = byYear.get(year);
      byYear.set(year, {
        total: (prev?.total ?? 0) + item.purchasePrice,
        topItem:
          !prev || item.purchasePrice > (prev.topItem.purchasePrice ?? 0) ? item : prev.topItem,
      });
    }
    return Array.from(byYear.entries())
      .sort(([a], [b]) => a - b)
      .map(([year, { total, topItem }]) => ({ year: String(year), total, topItem }));
  }, [items]);

  if (allData.length === 0) return null;

  const maxStart = Math.max(0, allData.length - WINDOW);
  const start = windowStart ?? maxStart;
  const chartData = allData.slice(start, start + WINDOW);

  const innerWidth = WIDTH - MARGIN.left - MARGIN.right;
  const innerHeight = HEIGHT - MARGIN.top - MARGIN.bottom;

  const windowMax = Math.max(...chartData.map((d) => d.total), 1);
  const yScale = scaleLinear({ domain: [0, windowMax], range: [innerHeight, 0], nice: true });
  const xScale = scaleBand({
    domain: chartData.map((d) => d.year),
    range: [0, innerWidth],
    padding: 0.3,
  });

  return (
    <div className="relative w-[300px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <div className="mb-1 flex items-center justify-between">
        <button
          type="button"
          className="rounded p-0.5 text-muted-foreground transition-colors hover:text-foreground disabled:opacity-30"
          disabled={start <= 0}
          onClick={() => setWindowStart(Math.max(0, start - 1))}
        >
          <ChevronLeftIcon className="size-4" />
        </button>
        <DashboardLabel className="mt-0">Spending by Year</DashboardLabel>
        <button
          type="button"
          className="rounded p-0.5 text-muted-foreground transition-colors hover:text-foreground disabled:opacity-30"
          disabled={start >= maxStart}
          onClick={() => setWindowStart(Math.min(maxStart, start + 1))}
        >
          <ChevronRightIcon className="size-4" />
        </button>
      </div>
      <svg
        ref={svgRef}
        width={WIDTH}
        height={HEIGHT}
        aria-hidden="true"
        onMouseLeave={() => setTooltip(null)}
      >
        <Group left={MARGIN.left} top={MARGIN.top}>
          <AxisLeft
            scale={yScale}
            numTicks={4}
            tickFormat={(v) => formatUsdAsMoney(Number(v), rate)}
            tickLabelProps={{
              fontSize: 10,
              fill: 'hsl(var(--muted-foreground))',
              textAnchor: 'end',
              dx: -4,
            }}
            hideTicks
            hideAxisLine
          />
          <line
            x1={0}
            x2={innerWidth}
            y1={innerHeight}
            y2={innerHeight}
            stroke="hsl(var(--border))"
            strokeWidth={1}
          />
          {chartData.map((entry) => {
            const barHeight = innerHeight - yScale(entry.total);
            const x = xScale(entry.year) ?? 0;
            return (
              <Bar
                key={entry.year}
                x={x}
                y={innerHeight - barHeight}
                width={xScale.bandwidth()}
                height={barHeight}
                fill={BAR_COLOR}
                rx={2}
                onMouseEnter={(e) => {
                  const cardRect = svgRef.current?.closest('.relative')?.getBoundingClientRect();
                  setTooltip({
                    total: entry.total,
                    topItem: entry.topItem,
                    x: e.clientX - cardRect.left,
                    y: e.clientY - cardRect.top,
                  });
                }}
              />
            );
          })}
          <AxisBottom
            top={innerHeight}
            scale={xScale}
            tickLabelProps={{
              fontSize: 10,
              fill: 'hsl(var(--muted-foreground))',
              textAnchor: 'middle',
            }}
            hideTicks
            hideAxisLine
          />
        </Group>
      </svg>
      {tooltip && (
        <div
          className="pointer-events-none absolute z-10 grid gap-1.5 rounded-xl bg-popover px-2.5 py-2 text-xs text-popover-foreground shadow-lg ring-1 ring-foreground/5"
          style={{ left: tooltip.x + 10, top: tooltip.y - 72 }}
        >
          <span className="font-semibold">Total: {formatUsdAsMoney(tooltip.total, rate)}</span>
          <div className="flex items-center gap-1.5">
            <ItemAvatar
              item={tooltip.topItem}
              photo={photoByItemId.get(tooltip.topItem.id)}
              size="sm"
            />
            <span className="text-muted-foreground">
              {tooltip.topItem.name.length > 7
                ? `${tooltip.topItem.name.slice(0, 7)}…`
                : tooltip.topItem.name}
              <span className="ml-1 font-mono font-medium text-foreground">
                {((tooltip.topItem.purchasePrice / tooltip.total) * 100).toFixed(0)}%
              </span>
            </span>
          </div>
        </div>
      )}
    </div>
  );
};

export default ItemSpendingByYearCard;
