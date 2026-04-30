import React from 'react'
import { Label, Pie, PieChart } from 'recharts'
import type { Item } from '../../../db'
import { type ItemColor, normalizeItemColor } from '../../../itemColor'
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '../../ui/chart'

// Recharts needs a solid color — map each item color to a usable hex
const CHART_COLOR: Record<ItemColor, string> = {
  red:              '#dc2626',
  orange:           '#ea580c',
  yellow:           '#facc15',
  green:            '#16a34a',
  blue:             '#2563eb',
  purple:           '#9333ea',
  pink:             '#ec4899',
  brown:            '#92400e',
  navy:             '#1e3a8a',
  olive:            '#4d7c0f',
  maroon:           '#7f1d1d',
  black:            '#0f172a',
  white:            '#e2e8f0',
  gray:             '#6b7280',
  beige:            '#d6c7a1',
  silver:           '#cbd5e1',
  gold:             '#eab308',
  'rose gold':      '#b76e79',
  transparent:      '#94a3b8',
  'black and white':'#475569',
  multicolor:       '#a855f7',
}

type ItemColorsCardProps = {
  items: Item[]
}

const ItemColorsCard: React.FC<ItemColorsCardProps> = ({ items }) => {
  const chartData = React.useMemo(() => {
    const counts = new Map<ItemColor, number>()
    for (const item of items) {
      const color = normalizeItemColor(item.color)
      counts.set(color, (counts.get(color) ?? 0) + 1)
    }
    const sorted = Array.from(counts.entries())
      .filter(([, count]) => count > 0)
      .sort((a, b) => b[1] - a[1])
    const total = sorted.reduce((s, [, c]) => s + c, 0)
    const threshold = total * 0.02
    const main: typeof sorted = []
    let otherCount = 0
    for (const entry of sorted) {
      if (entry[1] >= threshold) main.push(entry)
      else otherCount += entry[1]
    }
    const result = main.map(([color, count]) => ({
      color,
      count,
      fill: `var(--color-${color.replace(/\s+/g, '-')})`,
    }))
    if (otherCount > 0) result.push({ color: 'other' as ItemColor, count: otherCount, fill: 'var(--color-other)' })
    return result
  }, [items])

  const chartConfig = React.useMemo((): ChartConfig => {
    return Object.fromEntries([
      ...chartData
        .filter((d) => d.color !== 'other')
        .map(({ color }) => [
          color.replace(/\s+/g, '-'),
          { label: color.charAt(0).toUpperCase() + color.slice(1), color: CHART_COLOR[color as ItemColor] },
        ]),
      ['other', { label: 'Other', color: 'hsl(0, 0%, 85%)' }],
    ])
  }, [chartData])

  if (chartData.length === 0) return null

  return (
    <div className="w-[260px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <ChartContainer config={chartConfig} className="h-[210px] w-full">
        <PieChart>
          <Pie
            data={chartData}
            dataKey="count"
            nameKey="color"
            innerRadius={52}
            outerRadius={78}
            paddingAngle={2}
          >
            <Label value="Colors" position="center" style={{ fontSize: 12, fontWeight: 500, fill: 'hsl(var(--muted-foreground))' }} />
          </Pie>
          <ChartTooltip content={<ChartTooltipContent nameKey="color" hideLabel />} />
        </PieChart>
      </ChartContainer>
    </div>
  )
}

export default ItemColorsCard
