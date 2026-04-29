import React from 'react'
import { useLiveQuery } from 'dexie-react-hooks'
import BackLinkButton from '../app/BackLinkButton'
import { useHomeFiltersStore } from '../../store'
import { getAllItems } from '../../itemStore'
import {
  filterHomeItems,
  filterHomeItemsBySearch,
  parseSearchQuery,
} from '../home/itemList/homeItemListUtils'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'

const formatWeight = (weight: number): string => `${weight.toFixed(2)} kg`
const formatCost = (cost: number): string => `$${cost.toFixed(2)}`

const ItemStatistics: React.FC = () => {
  const items = useLiveQuery(() => getAllItems())
  const {
    searchQuery,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  } = useHomeFiltersStore()

  const parsedSearchQuery = React.useMemo(
    () => parseSearchQuery(searchQuery),
    [searchQuery]
  )

  const visibleItems = React.useMemo(() => {
    const filteredItems = filterHomeItems(
      items ?? [],
      deselectedTags,
      deselectedMaterials,
      deselectedColors,
      deselectedSizes,
    )

    return filterHomeItemsBySearch(filteredItems, parsedSearchQuery)
  }, [items, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes, parsedSearchQuery])

  const totalWeight = React.useMemo(() => {
    return visibleItems.reduce((sum, item) => {
      return sum + (typeof item.weight === 'number' && Number.isFinite(item.weight) ? item.weight : 0)
    }, 0)
  }, [visibleItems])

  const totalCost = React.useMemo(() => {
    return visibleItems.reduce((sum, item) => {
      return sum + (Number.isFinite(item.purchasePrice) ? item.purchasePrice : 0)
    }, 0)
  }, [visibleItems])

  if (items === undefined) {
    return <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>
  }

  return (
    <div data-test-id="item-statistics-page" className="mx-auto max-w-4xl space-y-8 p-4 md:p-8">
      <div className="flex items-center justify-between gap-4">
        <BackLinkButton to="/" testId="item-statistics-back-link" />
      </div>

      <Card className="theme-surface space-y-6 rounded-3xl p-8 shadow-xl">
        <CardHeader className="p-0">
          <p className="theme-subtle-text text-xs font-black uppercase tracking-widest">Statistics</p>
          <CardTitle className="theme-heading mt-2 text-3xl font-black tracking-tight">Visible Items</CardTitle>
        </CardHeader>

        <CardContent className="grid gap-4 p-0 sm:grid-cols-3">
          <StatisticCard
            label="Visible / Total"
            value={`${visibleItems.length}/${items.length}`}
            testId="item-statistics-visible-count"
          />
          <StatisticCard
            label="Total Weight"
            value={formatWeight(totalWeight)}
            testId="item-statistics-total-weight"
          />
          <StatisticCard
            label="Total Cost"
            value={formatCost(totalCost)}
            testId="item-statistics-total-cost"
          />
        </CardContent>
      </Card>
    </div>
  )
}

const StatisticCard = ({ label, value, testId }: { label: string; value: string; testId: string }) => (
  <Card className="rounded-2xl border border-slate-100 bg-slate-50 p-5 dark:border-slate-800 dark:bg-slate-950/60">
    <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">{label}</span>
    <p data-test-id={testId} className="theme-heading mt-2 text-2xl font-black tracking-tight">{value}</p>
  </Card>
)

export default ItemStatistics
