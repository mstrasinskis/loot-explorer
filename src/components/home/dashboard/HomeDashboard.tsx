import React from 'react'
import type { Item } from '../../../db'
import ItemCountCard from './ItemCountCard'
import ItemWeightCard from './ItemWeightCard'

type HomeDashboardProps = {
  visibleItems: Item[]
  totalCount: number
}

const HomeDashboard: React.FC<HomeDashboardProps> = ({ visibleItems, totalCount }) => {
  const totalWeightKg = React.useMemo(
    () => visibleItems.reduce((sum, item) => sum + (item.weight ?? 0), 0),
    [visibleItems]
  )

  return (
    <div className="flex flex-wrap gap-4">
      <ItemCountCard visibleCount={visibleItems.length} totalCount={totalCount} />
      <ItemWeightCard totalWeightKg={totalWeightKg} />
    </div>
  )
}

export default HomeDashboard
