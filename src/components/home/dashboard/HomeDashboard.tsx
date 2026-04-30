import React from 'react'
import type { Item } from '../../../db'
import { getItemVolumeLiters, litersToVans } from '../../../utils/itemVolume'
import { isItemSize } from '../../../itemSize'
import ItemCountCard from './ItemCountCard'
import ItemWeightCard from './ItemWeightCard'
import ItemVolumeCard from './ItemVolumeCard'
import ItemMaterialsCard from './ItemMaterialsCard'
import ItemTagsCard from './ItemTagsCard'
import ItemFinancialsCard from './ItemFinancialsCard'
import ItemCostPerUseCard from './ItemCostPerUseCard'

type HomeDashboardProps = {
  visibleItems: Item[]
  totalCount: number
}

const HomeDashboard: React.FC<HomeDashboardProps> = ({ visibleItems, totalCount }) => {
  const totalWeightKg = React.useMemo(
    () => visibleItems.reduce((sum, item) => sum + (item.weight ?? 0), 0),
    [visibleItems]
  )

  const { totalLiters, totalVans } = React.useMemo(() => {
    const totalLiters = visibleItems.reduce((sum, item) => {
      if (!isItemSize(item.size)) return sum
      return sum + getItemVolumeLiters(item.size)
    }, 0)
    return { totalLiters, totalVans: litersToVans(totalLiters) }
  }, [visibleItems])

  return (
    <div className="flex flex-wrap gap-4">
      <ItemCountCard visibleCount={visibleItems.length} totalCount={totalCount} />
      <ItemWeightCard totalWeightKg={totalWeightKg} />
      <ItemVolumeCard totalLiters={totalLiters} vans={totalVans} />
      <ItemMaterialsCard items={visibleItems} />
      <ItemTagsCard items={visibleItems} />
      <ItemFinancialsCard items={visibleItems} />
      <ItemCostPerUseCard items={visibleItems} />
    </div>
  )
}

export default HomeDashboard
