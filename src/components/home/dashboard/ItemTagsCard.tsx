import React from 'react'
import { Label, Pie, PieChart } from 'recharts'
import type { Item } from '../../../db'
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '../../ui/chart'

type ItemTagsCardProps = {
  items: Item[]
}

const ItemTagsCard: React.FC<ItemTagsCardProps> = ({ items }) => {
  const chartData = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of items) {
      for (const tag of item.tags ?? []) {
        if (tag) counts.set(tag, (counts.get(tag) ?? 0) + 1)
      }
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
    const result = main.map(([tag, count]) => ({
      tag,
      count,
      fill: `var(--color-${tag})`,
    }))
    if (otherCount > 0) result.push({ tag: 'other', count: otherCount, fill: 'var(--color-other)' })
    return result
  }, [items])

  const chartConfig = React.useMemo((): ChartConfig => {
    const mainEntries = chartData.filter((d) => d.tag !== 'other')
    return Object.fromEntries([
      ...mainEntries.map(({ tag }, index) => [
        tag,
        {
          label: tag,
          color: `hsl(${Math.round((index * 360) / mainEntries.length)}, 62%, 52%)`,
        },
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
            nameKey="tag"
            innerRadius={52}
            outerRadius={78}
            paddingAngle={2}
          >
            <Label value="Tags" position="center" style={{ fontSize: 12, fontWeight: 500, fill: 'hsl(var(--muted-foreground))' }} />
          </Pie>
          <ChartTooltip content={<ChartTooltipContent nameKey="tag" hideLabel />} />
        </PieChart>
      </ChartContainer>
    </div>
  )
}

export default ItemTagsCard
