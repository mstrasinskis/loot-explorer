import React from 'react'
import type { Item } from '../../../db'
import ErrorBoundary from '../../ui/ErrorBoundary'
import ItemCountCard from './ItemCountCard'
import ItemWeightCard from './ItemWeightCard'
import ItemColorCompactCard from './ItemColorCompactCard'
import ItemMaterialCompactCard from './ItemMaterialCompactCard'
import ItemTotalPriceCard from './ItemTotalPriceCard'
import ItemRadialSpendCard from './ItemRadialSpendCard'
import ItemHighestCostPerUseCard from './ItemHighestCostPerUseCard'
import ItemCostPerUseCard from './ItemCostPerUseCard'
import ItemDeclutterCard from './ItemDeclutterCard'
import ItemBiggestSinksCompactCard from './ItemBiggestSinksCompactCard'
import ItemSimilarityCard from './ItemSimilarityCard'
import ItemTagsWordCloudCard from './ItemTagsWordCloudCard'
import ItemTreemapCard from './ItemTreemapCard'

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

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 md:grid-flow-row-dense lg:grid-cols-6 lg:grid-rows-5 lg:aspect-[6/5]">
      <div className="lg:col-start-1 lg:row-start-1">
        <ErrorBoundary><ItemCountCard visibleCount={visibleItems.length} totalCount={totalCount} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-2 lg:row-start-1">
        <ErrorBoundary><ItemWeightCard totalWeightKg={totalWeightKg} /></ErrorBoundary>
      </div>
      <div className="md:col-span-2 lg:col-start-3 lg:row-start-1 lg:col-span-2">
        <ErrorBoundary><ItemColorCompactCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="md:col-span-2 lg:col-start-5 lg:row-start-1 lg:col-span-2">
        <ErrorBoundary><ItemMaterialCompactCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-1 lg:row-start-2">
        <ErrorBoundary><ItemTotalPriceCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="md:col-span-2 lg:col-start-2 lg:row-start-2 lg:col-span-4 lg:row-span-3">
        <ErrorBoundary><ItemRadialSpendCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-6 lg:row-start-2 lg:row-span-2">
        <ErrorBoundary><ItemHighestCostPerUseCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-1 lg:row-start-3">
        <ErrorBoundary><ItemCostPerUseCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-1 lg:row-start-4">
        <ErrorBoundary><ItemDeclutterCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-6 lg:row-start-4 lg:row-span-2">
        <ErrorBoundary><ItemBiggestSinksCompactCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      </div>
      <div className="lg:col-start-1 lg:row-start-5">
        <ErrorBoundary><ItemSimilarityCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      </div>
      <div className="md:col-span-2 lg:col-start-2 lg:row-start-5 lg:col-span-2">
        <ErrorBoundary><ItemTagsWordCloudCard items={visibleItems} /></ErrorBoundary>
      </div>
      <div className="md:col-span-2 lg:col-start-4 lg:row-start-5 lg:col-span-2">
        <ErrorBoundary><ItemTreemapCard items={visibleItems} photoByItemId={photoByItemId} /></ErrorBoundary>
      </div>
    </div>
  )
}

export default HomeDashboard
