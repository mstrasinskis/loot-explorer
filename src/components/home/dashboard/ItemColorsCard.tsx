import React from 'react'
import { Label, Pie, PieChart } from 'recharts'
import type { Item } from '../../../db'
import { type ItemColor, normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor'
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '../../ui/chart'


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
          { label: color.charAt(0).toUpperCase() + color.slice(1), color: ITEM_COLOR_HEX[color as ItemColor] },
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
