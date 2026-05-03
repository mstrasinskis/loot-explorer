import React from 'react'
import type { Item } from '../../../db'
import { getItemVolumeLiters, litersToVans } from '../../../utils/itemVolume'
import { isItemSize } from '../../../itemSize'
import ErrorBoundary from '../../ui/ErrorBoundary'
import ItemCountCard from './ItemCountCard'
import ItemWeightCard from './ItemWeightCard'
import ItemVolumeCard from './ItemVolumeCard'
import ItemMaterialsCard from './ItemMaterialsCard'
import ItemTagsCard from './ItemTagsCard'
import ItemTagChordCard from './ItemTagChordCard'
import ItemTagsWordCloudCard from './ItemTagsWordCloudCard'
import ItemFinancialsCard from './ItemFinancialsCard'
import ItemSpendingByYearCard from './ItemSpendingByYearCard'
import ItemRadialSpendCard from './ItemRadialSpendCard'
import ItemCostPerUseCard from './ItemCostPerUseCard'
import ItemBiggestSinksCard from './ItemBiggestSinksCard'
import ItemHighestCostPerUseCard from './ItemHighestCostPerUseCard'
import ItemDeclutterCard from './ItemDeclutterCard'
import ItemSimilarityCard from './ItemSimilarityCard'
import ItemColorsCard from './ItemColorsCard'
import ItemColorsMaterialsCard from './ItemColorsMaterialsCard'
import ItemTreemapCard from './ItemTreemapCard'
import ItemHeartPathCard from './ItemHeartPathCard'
import ItemTopOrbitsCard from './ItemTopOrbitsCard'
import ItemAgeSpanCard from './ItemAgeSpanCard'
import ItemTotalPriceCard from './ItemTotalPriceCard'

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
      <ErrorBoundary><ItemCountCard visibleCount={visibleItems.length} totalCount={totalCount} /></ErrorBoundary>
      <ErrorBoundary><ItemWeightCard totalWeightKg={totalWeightKg} /></ErrorBoundary>
      {/*<ErrorBoundary><ItemVolumeCard totalLiters={totalLiters} vans={totalVans} /></ErrorBoundary>*/}
      {/*<ErrorBoundary><ItemMaterialsCard items={visibleItems} /></ErrorBoundary>*/}
      {/*<ErrorBoundary><ItemTagsCard items={visibleItems} /></ErrorBoundary>*/}
      {/*<ErrorBoundary><ItemTagChordCard items={visibleItems} /></ErrorBoundary>*/}
      <ErrorBoundary><ItemTagsWordCloudCard items={visibleItems} /></ErrorBoundary>
      <ErrorBoundary><ItemTotalPriceCard items={visibleItems} /></ErrorBoundary>
      <ErrorBoundary><ItemFinancialsCard items={visibleItems} /></ErrorBoundary>
      {/*<ErrorBoundary><ItemSpendingByYearCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>*/}
      <ErrorBoundary><ItemRadialSpendCard items={visibleItems} /></ErrorBoundary>
      <ErrorBoundary><ItemCostPerUseCard items={visibleItems} /></ErrorBoundary>
      <ErrorBoundary><ItemBiggestSinksCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      <ErrorBoundary><ItemHighestCostPerUseCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      {/*<ErrorBoundary><ItemColorsCard items={visibleItems} /></ErrorBoundary>*/}
      <ErrorBoundary><ItemColorsMaterialsCard items={visibleItems} /></ErrorBoundary>
      <ErrorBoundary><ItemTreemapCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      <ErrorBoundary><ItemDeclutterCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      <ErrorBoundary><ItemSimilarityCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      {/*<ErrorBoundary><ItemHeartPathCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>*/}
      <ErrorBoundary><ItemTopOrbitsCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      <ErrorBoundary><ItemAgeSpanCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
    </div>
  )
}

export default HomeDashboard
