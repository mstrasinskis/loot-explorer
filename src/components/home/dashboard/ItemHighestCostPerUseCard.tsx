import React from 'react'
import { useNavigate } from 'react-router-dom'
import { Bar, BarChart, Cell, LabelList, XAxis, YAxis } from 'recharts'
import type { Item } from '../../../db'
import { createCostPerUseById } from '../itemList/homeItemListUtils'
import {
  ChartContainer,
  ChartTooltip,
  type ChartConfig,
} from '../../ui/chart'
import { DashboardLabel } from './DashboardText'

const AVATAR_R = 12
const BAR_COLOR = 'hsl(var(--foreground))'

type CostEntry = {
  id: string
  name: string
  costPerUse: number
}

const CHART_CONFIG: ChartConfig = {
  costPerUse: { label: 'Cost per Use', color: BAR_COLOR },
}

type TooltipPayloadEntry = {
  payload?: CostEntry
}

const CustomTooltip: React.FC<{ active?: boolean; payload?: TooltipPayloadEntry[] }> = ({ active, payload }) => {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  if (!d) return null
  return (
    <div className="grid min-w-36 gap-1 rounded-xl bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-lg ring-1 ring-foreground/5">
      <span className="font-semibold">{d.name}</span>
      <span className="text-muted-foreground">
        Cost per use: <span className="font-mono font-medium text-foreground">${d.costPerUse.toFixed(2)}</span>
      </span>
    </div>
  )
}

type ItemHighestCostPerUseCardProps = {
  items: Item[]
  photoByItemId: ReadonlyMap<string, string>
}

const ItemHighestCostPerUseCard: React.FC<ItemHighestCostPerUseCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate()

  const chartData = React.useMemo<CostEntry[]>(() => {
    const costPerUseById = createCostPerUseById(items)
    return items
      .map((item) => ({
        id: item.id,
        name: item.name,
        costPerUse: costPerUseById.get(item.id) ?? 0,
      }))
      .filter((e) => e.costPerUse > 0)
      .sort((a, b) => b.costPerUse - a.costPerUse)
      .slice(0, 5)
  }, [items])

  const yDomainMin = React.useMemo(() => {
    const min = chartData.at(-1)?.costPerUse ?? 1
    return Math.max(0.01, min / 2)
  }, [chartData])

  const renderAvatarLabel = React.useCallback(
    (props: { x?: number; y?: number; width?: number; value?: string }) => {
      const { x = 0, y = 0, width = 0, value } = props
      if (!value) return null
      const photo = photoByItemId.get(value)
      const cx = x + width / 2
      const cy = y - AVATAR_R - 4
      const clipId = `cpu-clip-${value}`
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
      )
    },
    [photoByItemId]
  )

  if (chartData.length === 0) return null

  return (
    <div className="w-[300px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-1 block text-center">Highest Cost per Use</DashboardLabel>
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
            tickFormatter={(v: number) => `$${v}`}
            tick={{ fontSize: 10 }}
            width={38}
          />
          <ChartTooltip content={<CustomTooltip />} cursor={{ fill: 'hsl(var(--muted)/0.4)' }} />
          <Bar dataKey="costPerUse" radius={[4, 4, 0, 0]} cursor="pointer" isAnimationActive={false} onClick={(data: CostEntry) => navigate(`/item/${data.id}`)}>
            {chartData.map((entry) => (
              <Cell key={entry.id} fill={BAR_COLOR} />
            ))}
            <LabelList dataKey="id" content={renderAvatarLabel} />
          </Bar>
        </BarChart>
      </ChartContainer>
    </div>
  )
}

export default ItemHighestCostPerUseCard
