import React from 'react'
import { ChartPieIcon } from '@heroicons/react/24/outline'
import { Link, useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import type { ItemPhoto } from '../../db'
import { useHomeFiltersStore, useUserStore } from '../../store'
import HomeFiltersBox from './HomeFiltersBox'
import { deleteItemWithPhoto, getAllItems, getItemPhotosByItemIds, updateItemUsageHistory } from '../../itemStore'
import { resolveHomeItemViewMode } from '../../homeItemViewMode'
import { appendUsageHistoryEntry, isUsagePaused } from '../../usageHistory'
import HomeItemCard from './itemList/HomeItemCard'
import HomeItemTable from './itemList/HomeItemTable'
import HomeDashboard from './dashboard/HomeDashboard'
import HomeSearchBar from './itemList/HomeSearchBar'
import HomeSortControls from './itemList/HomeSortControls'
import { useAppDialog } from '../../hooks/useAppDialog'
import { isItemOwnerMe } from '../../itemOwner'
import { BooleanToggleField } from '../fields/BooleanToggleField'
import { Button } from '../ui/button'
import { ToggleGroup, ToggleGroupItem } from '../ui/toggle-group'
import {
  createCostPerUseById,
  createMonthlyCostById,
  filterHomeItems,
  filterHomeItemsBySearch,
  getVisibleItemsLabel,
  parseSearchQuery,
  sortHomeItems,
} from './itemList/homeItemListUtils'

type HomeItemListProps = {
  headerActions?: React.ReactNode
}

const HomeItemList: React.FC<HomeItemListProps> = ({ headerActions }) => {
  const navigate = useNavigate()
  const { dialogNode, showConfirm } = useAppDialog()
  const items = useLiveQuery(() => getAllItems())
  const itemIds = React.useMemo(
    () => (items ?? []).map((item) => item.id),
    [items]
  )
  const itemIdsKey = React.useMemo(
    () => itemIds.join('|'),
    [itemIds]
  )
  const itemPhotos = useLiveQuery(
    async (): Promise<ItemPhoto[]> => {
      if (itemIds.length === 0) {
        return []
      }

      return getItemPhotosByItemIds(itemIds)
    },
    [itemIdsKey]
  )
  const sourceItems = React.useMemo(() => items ?? [], [items])
  const {
    searchQuery,
    setSearchQuery,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  } = useHomeFiltersStore()
  const homeItemViewMode = useUserStore((state) => state.homeItemViewMode)
  const setHomeItemViewMode = useUserStore((state) => state.setHomeItemViewMode)
  const sortCriterion = useUserStore((state) => state.homeSortCriterion)
  const sortDirection = useUserStore((state) => state.homeSortDirection)
  const setSortCriterion = useUserStore((state) => state.setHomeSortCriterion)
  const setSortDirection = useUserStore((state) => state.setHomeSortDirection)
  const [isOnlyMyStuffEnabled, setIsOnlyMyStuffEnabled] = React.useState(false)
  const resolvedHomeItemViewMode = React.useMemo(
    () => resolveHomeItemViewMode(homeItemViewMode),
    [homeItemViewMode]
  )
  const isCompactHomeView = resolvedHomeItemViewMode === 'compact'
  const photoByItemId = React.useMemo(
    () => new Map((itemPhotos ?? []).map((photoRecord) => [photoRecord.itemId, photoRecord.thumbnail ?? photoRecord.photo])),
    [itemPhotos]
  )

  const deleteItem = async (id: string) => {
    await deleteItemWithPhoto(id)
  }

  const confirmDeleteItem = async (id: string) => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This removes the item and its photo from your collection.',
      variant: 'danger',
      confirmLabel: 'Delete',
    })

    if (shouldDelete) {
      await deleteItem(id)
    }
  }

  const toggleUsagePaused = async (id: string) => {
    const targetItem = (items ?? []).find((item) => item.id === id)
    if (!targetItem) {
      return
    }

    const nextEventType = isUsagePaused(targetItem.usageHistory) ? 'resume' : 'pause'
    await updateItemUsageHistory(id, appendUsageHistoryEntry(targetItem.usageHistory, nextEventType))
  }

  const filteredItems = React.useMemo(() => {
    return filterHomeItems(
      items ?? [],
      deselectedTags,
      deselectedMaterials,
      deselectedColors,
      deselectedSizes,
    )
  }, [items, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes])

  const shouldShowOnlyMyStuffToggle = React.useMemo(() => {
    return sourceItems.some((item) => !isItemOwnerMe(item.owner))
  }, [sourceItems])

  const ownerFilteredItems = React.useMemo(() => {
    if (!isOnlyMyStuffEnabled) {
      return filteredItems
    }

    return filteredItems.filter((item) => isItemOwnerMe(item.owner))
  }, [filteredItems, isOnlyMyStuffEnabled])

  const parsedSearchQuery = React.useMemo(
    () => parseSearchQuery(searchQuery),
    [searchQuery]
  )

  const searchFilteredItems = React.useMemo(() => {
    return filterHomeItemsBySearch(ownerFilteredItems, parsedSearchQuery)
  }, [ownerFilteredItems, parsedSearchQuery])

  const totalItemsCount = sourceItems.length
  const visibleItemsCount = searchFilteredItems.length
  const visibleItemsLabel = React.useMemo(
    () => getVisibleItemsLabel(visibleItemsCount, totalItemsCount),
    [visibleItemsCount, totalItemsCount]
  )
  const monthlyCostById = React.useMemo(() => {
    return createMonthlyCostById(searchFilteredItems)
  }, [searchFilteredItems])
  const costPerUseById = React.useMemo(() => {
    return createCostPerUseById(searchFilteredItems)
  }, [searchFilteredItems])

  const sortedItems = React.useMemo(() => {
    return sortHomeItems(searchFilteredItems, monthlyCostById, costPerUseById, sortCriterion, sortDirection)
  }, [searchFilteredItems, monthlyCostById, costPerUseById, sortCriterion, sortDirection])

  return (
    <section data-test-id="home-item-list" data-home-view-mode={resolvedHomeItemViewMode}>
      <nav
        data-test-id="home-header-block"
        className="w-full overflow-visible border-b border-slate-200 bg-white/95 shadow-sm dark:border-slate-800 dark:bg-slate-900/95"
      >
        <div className="mx-auto max-w-6xl px-4 py-3 md:px-8">
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
            <div aria-hidden="true" />
            <h1 className="theme-heading text-center text-2xl font-black tracking-tight md:text-3xl">
              Saccus
            </h1>
            <div className="flex min-w-0 justify-end">
              {headerActions}
            </div>
          </div>

          <div className="mt-3 flex items-stretch gap-3">
            <HomeSearchBar value={searchQuery} onChange={setSearchQuery} onClear={() => setSearchQuery('')} />

            <HomeFiltersBox items={sourceItems} visibleItems={searchFilteredItems} />
          </div>
        </div>
      </nav>

      <div className="mx-auto max-w-6xl space-y-6 px-4 pt-6 md:px-8">
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-2">
            <span data-test-id="filters-summary" className="theme-subtle-text text-sm font-medium">
              <span className="theme-muted-text">{visibleItemsLabel}</span>{' '}
              <span data-test-id="item-count-display">{visibleItemsCount}/{totalItemsCount}</span>
            </span>
            <Button asChild variant="outline" size="icon">
              <Link
                to="/statistics"
                data-test-id="item-statistics-link"
                aria-label="View item statistics"
                title="View item statistics"
              >
                <ChartPieIcon className="h-4 w-4" aria-hidden="true" />
              </Link>
            </Button>
          </div>

          <div className="flex items-center gap-2">
            {shouldShowOnlyMyStuffToggle && (
              <div
                className={`rounded-full border px-3 py-1.5 ${
                  isOnlyMyStuffEnabled
                    ? 'border-blue-300 bg-blue-100 text-blue-900 dark:border-blue-700 dark:bg-blue-950/70 dark:text-blue-100'
                    : 'border-slate-200 bg-white text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
                }`}
              >
                <BooleanToggleField
                  value={isOnlyMyStuffEnabled}
                  onChange={setIsOnlyMyStuffEnabled}
                  testId="home-only-my-stuff-toggle"
                  ariaLabel="Only mine"
                  labelContent={<span className="text-[10px] font-bold uppercase tracking-[0.18em]">Only mine</span>}
                />
              </div>
            )}
            <ToggleGroup
              type="single"
              data-test-id="home-view-mode-toggle"
              value={resolvedHomeItemViewMode}
              onValueChange={(value) => {
                if (value) setHomeItemViewMode(value as 'compact' | 'standard' | 'dashboard' | 'table')
              }}
              variant="outline"
              size="sm"
              className="rounded-4xl border border-border overflow-hidden"
            >
              <ToggleGroupItem value="compact" aria-label="Compact view" className="rounded-none border-0 border-r border-border px-3 text-xs font-semibold">
                Compact
              </ToggleGroupItem>
              <ToggleGroupItem value="standard" aria-label="Standard view" className="rounded-none border-0 border-r border-border px-3 text-xs font-semibold">
                Standard
              </ToggleGroupItem>
              <ToggleGroupItem value="dashboard" aria-label="Dashboard view" className="rounded-none border-0 border-r border-border px-3 text-xs font-semibold">
                Dashboard
              </ToggleGroupItem>
              <ToggleGroupItem value="table" aria-label="Table view" className="rounded-none border-0 px-3 text-xs font-semibold">
                Table
              </ToggleGroupItem>
            </ToggleGroup>

            <HomeSortControls
              sortCriterion={sortCriterion}
              sortDirection={sortDirection}
              onSortCriterionChange={setSortCriterion}
              onSortDirectionChange={setSortDirection}
            />
          </div>
        </div>

        {resolvedHomeItemViewMode === 'table' ? (
          <HomeItemTable
            items={sortedItems}
            photoByItemId={photoByItemId}
            costPerUseById={costPerUseById}
            onOpen={(id) => navigate(`/item/${id}`)}
          />
        ) : resolvedHomeItemViewMode === 'dashboard' ? (
          <HomeDashboard
            visibleItems={sortedItems}
            totalCount={totalItemsCount}
            photoByItemId={photoByItemId}
          />
        ) : (
          <div className={isCompactHomeView
            ? 'grid grid-cols-6 sm:grid-cols-12 md:grid-cols-16 lg:grid-cols-20 gap-2'
            : 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4'
          }>
            {sortedItems.map((item) => (
              <HomeItemCard
                key={item.id}
                item={item}
                itemPhoto={photoByItemId.get(item.id)}
                isCompactHomeView={isCompactHomeView}
                monthlyOwnershipCost={monthlyCostById.get(item.id) ?? 0}
                costPerUse={costPerUseById.get(item.id) ?? 0}
                onOpen={(id) => navigate(`/item/${id}`)}
                onToggleUsagePaused={(id) => {
                  void toggleUsagePaused(id)
                }}
                onDelete={(id) => {
                  void confirmDeleteItem(id)
                }}
              />
            ))}
          </div>
        )}

        {searchFilteredItems.length === 0 && (
          <div data-test-id="empty-state" className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-20 text-center dark:border-slate-700">
            <p className="theme-subtle-text text-lg font-medium">
              {parsedSearchQuery.includeTerms.length === 0 && parsedSearchQuery.excludeTerms.length === 0
                ? 'No items found. Start by taking a photo!'
                : 'No items match your current filters and search.'}
            </p>
          </div>
        )}
      </div>
      {dialogNode}
    </section>
  )
}

export default HomeItemList
