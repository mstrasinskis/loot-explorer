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
import ItemBiggestSinksCard from './ItemBiggestSinksCard'
import ItemHighestCostPerUseCard from './ItemHighestCostPerUseCard'
import ItemDeclutterCard from './ItemDeclutterCard'
import ItemSimilarityCard from './ItemSimilarityCard'
import ItemColorsCard from './ItemColorsCard'

type HomeDashboardProps = {
  visibleItems: Item[]
  totalCount: number
  photoByItemId: ReadonlyMap<string, string>
}

const HomeDashboard: React.FC<HomeDashboardProps> = ({ visibleItems, totalCount, photoByItemId }) => {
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
      <ItemBiggestSinksCard items={visibleItems} photoByItemId={photoByItemId} />
      <ItemHighestCostPerUseCard items={visibleItems} photoByItemId={photoByItemId} />
      <ItemColorsCard items={visibleItems} />
      <ItemDeclutterCard items={visibleItems} photoByItemId={photoByItemId} />
      <ItemSimilarityCard items={visibleItems} photoByItemId={photoByItemId} />
    </div>
  )
}

export default HomeDashboard
