import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Bar, BarChart, Cell, LabelList, XAxis, YAxis } from 'recharts';
import type { Item } from '../../../db';
import { normalizeAnnualUpkeep, calculateMonthsOwned } from '../../../utils/itemCostUtils';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';
import { ChartContainer, ChartTooltip, type ChartConfig } from '../../../components/ui/chart';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';

const AVATAR_R = 12;
const BAR_COLOR = 'hsl(var(--foreground))';

type SinkEntry = {
  id: string;
  name: string;
  totalSpent: number;
  purchasePrice: number;
  upkeepTotal: number;
  yearsOwned: number;
};

const CHART_CONFIG: ChartConfig = {
  totalSpent: { label: 'Total Spent', color: BAR_COLOR },
};

type TooltipPayloadEntry = {
  payload?: SinkEntry;
};

const CustomTooltip: React.FC<{ active?: boolean; payload?: TooltipPayloadEntry[] }> = ({
  active,
  payload,
}) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  if (!d) return null;
  return (
    <div className="grid min-w-36 gap-1 rounded-xl bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-lg ring-1 ring-foreground/5">
      <span className="font-semibold">{d.name}</span>
      <span className="text-muted-foreground">
        Total:{' '}
        <span className="font-mono font-medium text-foreground">{formatUsdAsMoney(d.totalSpent, rate)}</span>
      </span>
      <span className="text-muted-foreground">
        Purchase:{' '}
        <span className="font-mono font-medium text-foreground">{formatUsdAsMoney(d.purchasePrice, rate)}</span>
      </span>
      {d.upkeepTotal > 0 && (
        <span className="text-muted-foreground">
          Upkeep:{' '}
          <span className="font-mono font-medium text-foreground">{formatUsdAsMoney(d.upkeepTotal, rate)}</span>{' '}
          over {d.yearsOwned.toFixed(1)}yr
        </span>
      )}
    </div>
  );
};

type ItemBiggestSinksCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemBiggestSinksCard: React.FC<ItemBiggestSinksCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();
  const rate = useUserStore((s) => s.moneyConversionRate);
  const chartData = React.useMemo<SinkEntry[]>(() => {
    return items
      .map((item) => {
        const yearsOwned = Math.max(0, calculateMonthsOwned(item.purchaseDate) / 12);
        const upkeepTotal = normalizeAnnualUpkeep(item.annualUpkeep) * yearsOwned;
        return {
          id: item.id,
          name: item.name,
          totalSpent: (item.purchasePrice ?? 0) + upkeepTotal,
          purchasePrice: item.purchasePrice ?? 0,
          upkeepTotal,
          yearsOwned,
        };
      })
      .sort((a, b) => b.totalSpent - a.totalSpent)
      .slice(0, 5);
  }, [items]);

  const yDomainMin = React.useMemo(() => {
    const min = chartData.at(-1)?.totalSpent ?? 1;
    return Math.max(0.01, min / 2);
  }, [chartData]);

  const renderAvatarLabel = React.useCallback(
    (props: { x?: number; y?: number; width?: number; value?: string }) => {
      const { x = 0, y = 0, width = 0, value } = props;
      if (!value) return null;
      const photo = photoByItemId.get(value);
      const cx = x + width / 2;
      const cy = y - AVATAR_R - 4;
      const clipId = `sink-clip-${value}`;
      return (
        <g key={value}>
          <defs>
            <clipPath id={clipId}>
              <circle cx={cx} cy={cy} r={AVATAR_R} />
            </clipPath>
          </defs>
          {photo ? (
            <image
              href={photo}
              x={cx - AVATAR_R}
              y={cy - AVATAR_R}
              width={AVATAR_R * 2}
              height={AVATAR_R * 2}
              clipPath={`url(#${clipId})`}
              preserveAspectRatio="xMidYMid slice"
            />
          ) : (
            <circle cx={cx} cy={cy} r={AVATAR_R} fill="hsl(var(--muted))" />
          )}
        </g>
      );
    },
    [photoByItemId],
  );

  return (
    <div className="w-[300px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-1 block text-center">Money Sinks</DashboardLabel>
      <ChartContainer config={CHART_CONFIG} className="h-[210px] w-full">
        <BarChart
          data={chartData}
          margin={{ top: AVATAR_R * 2 + 8, right: 8, bottom: 4, left: 8 }}
          barCategoryGap="25%"
        >
          <XAxis dataKey="id" tickLine={false} axisLine={false} tick={false} />
          <YAxis
            scale="log"
            domain={[yDomainMin, 'auto']}
            allowDataOverflow
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => formatUsdAsMoney(v, rate)}
            tick={{ fontSize: 10 }}
            width={38}
          />
          <ChartTooltip content={<CustomTooltip />} cursor={{ fill: 'hsl(var(--muted)/0.4)' }} />
          <Bar
            dataKey="totalSpent"
            radius={[4, 4, 0, 0]}
            cursor="pointer"
            onClick={(data: SinkEntry) => navigate(routes.inventoryItem(data.id))}
          >
            {chartData.map((entry) => (
              <Cell key={entry.id} fill={BAR_COLOR} />
            ))}
            <LabelList dataKey="id" content={renderAvatarLabel} />
          </Bar>
        </BarChart>
      </ChartContainer>
    </div>
  );
};

export default ItemBiggestSinksCard;
