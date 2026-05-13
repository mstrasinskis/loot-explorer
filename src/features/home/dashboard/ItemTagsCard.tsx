import React from 'react';
import { Bar, BarChart, LabelList, XAxis, YAxis } from 'recharts';
import type { Item } from '../../../db';
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '../../../components/ui/chart';
import { DashboardLabel } from './DashboardText';

const TOP_N = 8;
const BAR_COLOR = 'hsl(var(--chart-1))';

type TagEntry = { tag: string; count: number };

type ItemTagsCardProps = {
  items: Item[];
};

const CHART_CONFIG: ChartConfig = {
  count: { label: 'Items', color: BAR_COLOR },
};

const ItemTagsCard: React.FC<ItemTagsCardProps> = ({ items }) => {
  const chartData = React.useMemo((): TagEntry[] => {
    const counts = new Map<string, number>();
    for (const item of items) {
      for (const tag of item.tags ?? []) {
        if (tag) counts.set(tag, (counts.get(tag) ?? 0) + 1);
      }
    }
    return Array.from(counts.entries())
      .filter(([, count]) => count > 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N)
      .map(([tag, count]) => ({ tag, count }));
  }, [items]);

  const yDomainMin = React.useMemo(() => {
    const min = chartData.at(-1)?.count ?? 1;
    return Math.max(0.01, min / 2);
  }, [chartData]);

  if (chartData.length === 0) return null;

  return (
    <div className="w-[300px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-1 block text-center">Tags</DashboardLabel>
      <ChartContainer config={CHART_CONFIG} className="h-[210px] w-full">
        <BarChart
          data={chartData}
          layout="vertical"
          margin={{ top: 4, right: 90, bottom: 4, left: 8 }}
          barCategoryGap="20%"
        >
          <XAxis type="number" scale="log" domain={[yDomainMin, 'auto']} allowDataOverflow hide />
          <YAxis
            type="category"
            dataKey="tag"
            width={0}
            tickLine={false}
            axisLine={false}
            tick={false}
          />
          <ChartTooltip content={<ChartTooltipContent nameKey="tag" />} />
          <Bar dataKey="count" radius={[0, 4, 4, 0]} fill={BAR_COLOR} isAnimationActive={false}>
            <LabelList
              dataKey="tag"
              position="right"
              style={{ fontSize: 11, fill: 'hsl(var(--muted-foreground))' }}
              formatter={(v: string) => (v.length > 10 ? `${v.slice(0, 9)}…` : v)}
            />
          </Bar>
        </BarChart>
      </ChartContainer>
    </div>
  );
};

export default ItemTagsCard;
