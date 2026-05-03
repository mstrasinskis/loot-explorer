import React from 'react'
import { AspectRatio } from '../../ui/aspect-ratio'
import { DashboardValue, DashboardLabel } from './DashboardText'
import type { Item } from '../../../db'

type ItemTotalPriceCardProps = {
  items: Item[]
}

const ItemTotalPriceCard: React.FC<ItemTotalPriceCardProps> = ({ items }) => {
  const total = React.useMemo(
    () => items.reduce((s, item) => s + (item.purchasePrice ?? 0), 0),
    [items]
  )

  if (total === 0) return null

  const formatted = new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(total)

  return (
    <div className="w-full max-w-[200px]">
      <AspectRatio ratio={1}>
        <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
          <DashboardValue>{formatted}</DashboardValue>
          <DashboardLabel>Total</DashboardLabel>
        </div>
      </AspectRatio>
    </div>
  )
}

export default ItemTotalPriceCard
