import React from 'react'
import { AspectRatio } from '../../ui/aspect-ratio'
import { DashboardValue, DashboardLabel } from './DashboardText'

type ItemCountCardProps = {
  visibleCount: number
  totalCount: number
}

const ItemCountCard: React.FC<ItemCountCardProps> = ({ visibleCount, totalCount }) => {
  return (
    <div className="w-full max-w-[200px]">
      <AspectRatio ratio={1}>
        <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
          <DashboardValue>{visibleCount}</DashboardValue>
          <DashboardLabel>of {totalCount} items</DashboardLabel>
        </div>
      </AspectRatio>
    </div>
  )
}

export default ItemCountCard
