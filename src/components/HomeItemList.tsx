import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import { db, type Item, type ItemPhoto } from '../db'
import {
  ITEM_SIZES,
  getItemSizeDisplayName,
  getItemSizeSearchTerms,
  type ItemSize,
} from '../itemSize'
import { useHomeFiltersStore, useUserStore } from '../store'
import HomeFiltersBox from './HomeFiltersBox'
import { calculateRealMonthlyCost } from '../utils/itemCostUtils'
import ColorSwatch from './ColorSwatch'
import ItemTagChip from './ItemTagChip'
import PresentBadge from './PresentBadge'
import { normalizeItemColor } from '../itemColor'
import { deleteItemWithPhoto } from '../itemStore'
import { resolveHomeItemViewMode } from '../homeItemViewMode'
import { formatItemPurchasePrice, PRESENT_SEARCH_TEXT } from '../itemPresent'

const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()
const NAME_SORT_LOCALE_OPTIONS: Intl.CollatorOptions = { sensitivity: 'base' }

type ParsedSearchQuery = {
  includeTerms: string[]
  excludeTerms: string[]
}

const parseSearchQuery = (value: string): ParsedSearchQuery => {
  return value
    .split(',')
    .map(normalizeFilterValue)
    .filter((term) => term !== '')
    .reduce<ParsedSearchQuery>((parsed, term) => {
      if (term.startsWith('-') && term.length > 1 && term[1] !== ' ') {
        parsed.excludeTerms.push(term.slice(1))
        return parsed
      }

      parsed.includeTerms.push(term)
      return parsed
    }, { includeTerms: [], excludeTerms: [] })
}

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value)
}

type SortCriterion = 'purchaseDate' | 'price' | 'realMonthlyPrice' | 'weight'
type SortDirection = 'asc' | 'desc'

const HOME_THUMBNAIL_SCALE_BY_SIZE: Record<ItemSize, number> = {
  XS: 0.4,
  S: 0.6,
  M: 0.9,
  L: 1,
  XL: 1,
}

const DEFAULT_HOME_THUMBNAIL_SCALE = HOME_THUMBNAIL_SCALE_BY_SIZE.M
const HOME_ITEM_COMPACT_MEDIA_QUERY = '(max-width: 767px)'
// Keep thresholds declarative; selection logic below picks the highest matching ratio,
// so this list does not depend on declaration order.
const VISIBLE_ITEMS_RATIO_LABELS = [
  { minRatio: 1, label: 'All stuff' },
  { minRatio: 0.75, label: 'Most stuff' },
  { minRatio: 0.4, label: 'Some stuff' },
  { minRatio: 0.000001, label: 'A little' },
  { minRatio: 0, label: 'Nothing' },
] as const

const getHomeThumbnailScale = (size: unknown): number => {
  if (typeof size !== 'string') {
    return DEFAULT_HOME_THUMBNAIL_SCALE
  }

  const normalizedSize = size.toUpperCase()
  if (!isItemSize(normalizedSize)) {
    return DEFAULT_HOME_THUMBNAIL_SCALE
  }

  return HOME_THUMBNAIL_SCALE_BY_SIZE[normalizedSize]
}

const useIsCompactViewport = (): boolean => {
  const getMatches = () => {
    if (typeof window === 'undefined') {
      return false
    }

    return window.matchMedia(HOME_ITEM_COMPACT_MEDIA_QUERY).matches
  }

  const [isCompactViewport, setIsCompactViewport] = React.useState(getMatches)

  React.useEffect(() => {
    if (typeof window === 'undefined') {
      return undefined
    }

    const mediaQuery = window.matchMedia(HOME_ITEM_COMPACT_MEDIA_QUERY)
    const handleChange = (event: MediaQueryListEvent) => {
      setIsCompactViewport(event.matches)
    }

    setIsCompactViewport(mediaQuery.matches)

    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', handleChange)
      return () => mediaQuery.removeEventListener('change', handleChange)
    }

    mediaQuery.addListener(handleChange)
    return () => mediaQuery.removeListener(handleChange)
  }, [])

  return isCompactViewport
}

const compareNumbers = (left: number, right: number): number => {
  if (left === right) {
    return 0
  }

  return left < right ? -1 : 1
}

const getVisibleItemsLabel = (visibleCount: number, totalCount: number): string => {
  const visibleRatio = totalCount === 0 ? 0 : visibleCount / totalCount
  const matchingLabel = VISIBLE_ITEMS_RATIO_LABELS.reduce<(typeof VISIBLE_ITEMS_RATIO_LABELS)[number] | null>(
    (bestMatch, currentMatch) => {
      if (visibleRatio < currentMatch.minRatio) {
        return bestMatch
      }

      if (!bestMatch || currentMatch.minRatio > bestMatch.minRatio) {
        return currentMatch
      }

      return bestMatch
    },
    null
  )

  return matchingLabel?.label ?? 'Nothing'
}

const formatHomePurchaseDate = (timestamp: number): string => {
  return new Date(timestamp).toLocaleDateString()
}

const buildItemSearchText = (item: Item): string => {
  const localizedPurchasePrice = Number.isFinite(item.purchasePrice)
    ? item.purchasePrice.toLocaleString()
    : ''
  const localizedWeight = typeof item.weight === 'number' && Number.isFinite(item.weight)
    ? item.weight.toLocaleString()
    : ''

  return [
    item.name,
    item.owner,
    item.description,
    ...getItemSizeSearchTerms(item.size),
    item.tags.join(' '),
    normalizeItemColor(item.color),
    item.material,
    localizedPurchasePrice,
    localizedWeight,
    item.isPresent ? PRESENT_SEARCH_TEXT : '',
  ]
    .map((value) => normalizeFilterValue(value || ''))
    .join(' ')
}

const HomeItemList: React.FC = () => {
  const navigate = useNavigate()
  const items = useLiveQuery(() => db.items.toArray())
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

      return db.itemPhotos.where('itemId').anyOf(itemIds).toArray()
    },
    [itemIdsKey]
  )
  const {
    searchQuery,
    setSearchQuery,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  } = useHomeFiltersStore()
  const homeItemViewMode = useUserStore((state) => state.homeItemViewMode)
  const isCompactViewport = useIsCompactViewport()
  const resolvedHomeItemViewMode = React.useMemo(
    () => resolveHomeItemViewMode(homeItemViewMode, isCompactViewport),
    [homeItemViewMode, isCompactViewport]
  )
  const isCompactHomeView = resolvedHomeItemViewMode === 'compact'
  const [sortCriterion, setSortCriterion] = React.useState<SortCriterion>('purchaseDate')
  const [sortDirection, setSortDirection] = React.useState<SortDirection>('desc')
  const photoByItemId = React.useMemo(
    () => new Map((itemPhotos ?? []).map((photoRecord) => [photoRecord.itemId, photoRecord.photo])),
    [itemPhotos]
  )

  const deleteItem = async (id: string) => {
    await deleteItemWithPhoto(id)
  }

  const filteredItems = React.useMemo(() => {
    const sourceItems = items ?? []

    return sourceItems.filter((item) => {
      const normalizedTags = item.tags.map(normalizeFilterValue).filter((tag) => tag !== '')
      const normalizedMaterial = normalizeFilterValue(item.material || '')
      const normalizedColor = normalizeItemColor(item.color)
      const normalizedSize = (item.size || '').toUpperCase()

      const matchesTag = normalizedTags.some((tag) => !deselectedTags.includes(tag))
      const matchesMaterial = normalizedMaterial !== '' && !deselectedMaterials.includes(normalizedMaterial)
      const matchesColor = !deselectedColors.includes(normalizedColor)
      const matchesSize = isItemSize(normalizedSize) && !deselectedSizes.includes(normalizedSize)

      return matchesTag && matchesMaterial && matchesColor && matchesSize
    })
  }, [items, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes])

  const parsedSearchQuery = React.useMemo(
    () => parseSearchQuery(searchQuery),
    [searchQuery]
  )

  const searchFilteredItems = React.useMemo(() => {
    const { includeTerms, excludeTerms } = parsedSearchQuery
    if (includeTerms.length === 0 && excludeTerms.length === 0) {
      return filteredItems
    }

    return filteredItems.filter((item) => {
      const itemSearchText = buildItemSearchText(item)
      const matchesExcludedTerm = excludeTerms.some((term) => itemSearchText.includes(term))
      if (matchesExcludedTerm) {
        return false
      }

      if (includeTerms.length === 0) {
        return true
      }

      return includeTerms.some((term) => itemSearchText.includes(term))
    })
  }, [filteredItems, parsedSearchQuery])

  const sourceItems = items ?? []
  const totalItemsCount = sourceItems.length
  const visibleItemsCount = searchFilteredItems.length
  const visibleItemsLabel = React.useMemo(
    () => getVisibleItemsLabel(visibleItemsCount, totalItemsCount),
    [visibleItemsCount, totalItemsCount]
  )
  const monthlyCostById = React.useMemo(() => {
    return new Map(
      searchFilteredItems.map((item) => [
        item.id,
        calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate),
      ])
    )
  }, [searchFilteredItems])

  const sortedItems = React.useMemo(() => {
    const sorted = [...searchFilteredItems]

    sorted.sort((left, right) => {
      const leftMonthlyCost = monthlyCostById.get(left.id) ?? 0
      const rightMonthlyCost = monthlyCostById.get(right.id) ?? 0

      const leftWeight = typeof left.weight === 'number' && Number.isFinite(left.weight)
        ? left.weight
        : (sortDirection === 'asc' ? Number.POSITIVE_INFINITY : Number.NEGATIVE_INFINITY)
      const rightWeight = typeof right.weight === 'number' && Number.isFinite(right.weight)
        ? right.weight
        : (sortDirection === 'asc' ? Number.POSITIVE_INFINITY : Number.NEGATIVE_INFINITY)

      let primaryComparison = 0
      switch (sortCriterion) {
        case 'purchaseDate':
          primaryComparison = compareNumbers(left.purchaseDate, right.purchaseDate)
          break
        case 'price':
          primaryComparison = compareNumbers(left.purchasePrice || 0, right.purchasePrice || 0)
          break
        case 'realMonthlyPrice':
          primaryComparison = compareNumbers(leftMonthlyCost, rightMonthlyCost)
          break
        case 'weight':
          primaryComparison = compareNumbers(leftWeight, rightWeight)
          break
        default:
          primaryComparison = 0
      }

      if (primaryComparison !== 0) {
        return sortDirection === 'asc' ? primaryComparison : -primaryComparison
      }

      let tieBreakerComparison = 0
      switch (sortCriterion) {
        case 'price':
        case 'realMonthlyPrice':
          tieBreakerComparison = compareNumbers(right.purchaseDate, left.purchaseDate)
          break
        case 'weight':
          tieBreakerComparison = compareNumbers(left.purchasePrice || 0, right.purchasePrice || 0)
          break
        case 'purchaseDate':
          tieBreakerComparison = compareNumbers(right.purchasePrice || 0, left.purchasePrice || 0)
          break
        default:
          tieBreakerComparison = 0
      }

      if (tieBreakerComparison !== 0) {
        return tieBreakerComparison
      }

      const nameComparison = left.name.localeCompare(right.name, undefined, NAME_SORT_LOCALE_OPTIONS)
      if (nameComparison !== 0) {
        return nameComparison
      }

      return left.id.localeCompare(right.id)
    })

    return sorted
  }, [searchFilteredItems, monthlyCostById, sortCriterion, sortDirection])

  return (
    <section className="space-y-6" data-test-id="home-item-list" data-home-view-mode={resolvedHomeItemViewMode}>
      <div className="flex items-stretch gap-3">
        <div className="relative min-w-0 flex-1">
          <label htmlFor="home-search-input" className="sr-only">
            Search items
          </label>
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 dark:text-slate-500"
          >
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            id="home-search-input"
            type="search"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            data-test-id="home-search-input"
            placeholder="Search by name, owner, description, tags, color, material, size..."
            className="w-full rounded-2xl border border-slate-200 bg-white py-3 pl-10 pr-10 text-sm font-medium text-slate-700 shadow-sm transition-all placeholder:text-slate-400 focus:border-slate-300 focus:outline-none focus:ring-4 focus:ring-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-600 dark:focus:ring-slate-800"
          />
          {searchQuery !== '' && (
            <button
              type="button"
              data-test-id="home-search-clear"
              onClick={() => setSearchQuery('')}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 dark:text-slate-500 dark:hover:bg-slate-800 dark:hover:text-slate-300"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
              >
                <path d="M18 6 6 18" />
                <path d="m6 6 12 12" />
              </svg>
            </button>
          )}
        </div>

        <HomeFiltersBox items={sourceItems} visibleItems={searchFilteredItems} />
      </div>

      <div className="flex justify-between items-center gap-3">
        <div className="flex items-baseline gap-2">
          <span data-test-id="filters-summary" className="theme-subtle-text text-sm font-medium">
            <span className="theme-muted-text">{visibleItemsLabel}</span>{' '}
            {visibleItemsCount}/{totalItemsCount}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="home-sort-select" className="sr-only">Sort items</label>
          <select
            id="home-sort-select"
            data-test-id="home-sort-select"
            value={sortCriterion}
            onChange={(event) => setSortCriterion(event.target.value as SortCriterion)}
            className="h-9 rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:focus:ring-blue-950"
          >
            <option value="purchaseDate">Purchase Date</option>
            <option value="price">Price</option>
            <option value="realMonthlyPrice">Real Monthly Price</option>
            <option value="weight">Weight</option>
          </select>

          <button
            type="button"
            data-test-id="home-sort-direction-toggle"
            data-sort-direction={sortDirection}
            aria-label={`Sort direction: ${sortDirection === 'asc' ? 'ascending' : 'descending'}`}
            onClick={() => setSortDirection((currentDirection) => currentDirection === 'asc' ? 'desc' : 'asc')}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="h-4 w-4"
            >
              {sortDirection === 'asc' ? <path d="m12 5-5 5m5-5 5 5M12 5v14" /> : <path d="m12 19-5-5m5 5 5-5M12 19V5" />}
            </svg>
          </button>
        </div>
      </div>

      <div className={isCompactHomeView
        ? 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3'
        : 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4'
      }>
        {sortedItems.map(item => {
          const realMonthlyCost = monthlyCostById.get(item.id) ?? calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate)
          const thumbnailScale = getHomeThumbnailScale(item.size)
          const thumbnailDimension = `${thumbnailScale * 100}%`
          const itemPhoto = photoByItemId.get(item.id)
          const detailChips = [
            { key: `size-${item.id}`, label: item.size ? getItemSizeDisplayName(item.size) : 'N/A', testId: `item-size-${item.id}` },
            { key: `material-${item.id}`, label: item.material || 'N/A' },
            { key: `weight-${item.id}`, label: item.weight ? `${item.weight} kg` : 'N/A', testId: `item-weight-${item.id}` },
          ]

          return (
            <div
              key={item.id}
              onClick={() => navigate(`/item/${item.id}`)}
              data-test-id={`item-card-${item.id}`}
              className={`group relative overflow-hidden rounded-2xl border border-slate-100 bg-white shadow-sm transition-all duration-300 cursor-pointer active:scale-95 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 ${isCompactHomeView ? 'p-2' : ''}`}
            >
            {item.isPresent && (
              <PresentBadge
                testId={`item-present-badge-${item.id}`}
                className={isCompactHomeView ? 'left-2 top-2 h-8 w-8' : 'left-3 top-3'}
              />
            )}
            <div className={isCompactHomeView ? 'aspect-square relative overflow-hidden p-1' : 'aspect-square relative overflow-hidden p-2'}>
              <div className="w-full h-full flex items-center justify-center">
                <div
                  className="relative rounded-full overflow-hidden"
                  style={{ width: thumbnailDimension, height: thumbnailDimension }}
                >
                  {itemPhoto ? (
                    <img
                      src={itemPhoto}
                      alt={item.name}
                      className="w-full h-full object-cover rounded-full group-hover:scale-105 transition-transform duration-500"
                    />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center rounded-full bg-slate-200 text-slate-300 dark:bg-slate-800 dark:text-slate-500">
                      <span className="text-4xl">📦</span>
                    </div>
                  )}
                </div>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  if (confirm('Delete this item?')) void deleteItem(item.id)
                }}
                className="absolute top-2 right-2 rounded-full bg-white/90 p-2 shadow-sm opacity-0 transition-all duration-200 group-hover:opacity-100 hover:bg-red-500 hover:text-white dark:bg-slate-900/90 dark:text-slate-300"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className={isCompactHomeView ? 'px-1.5 pb-1.5 pt-2 space-y-1.5' : 'p-3 space-y-2'}>
              <div className="flex items-center gap-2">
                <ColorSwatch
                  color={item.color}
                  testId={`item-color-${item.id}`}
                  className={isCompactHomeView ? 'h-3 w-3 shrink-0' : 'h-3.5 w-3.5 shrink-0'}
                />
                <h3 data-test-id={`item-name-${item.id}`} className="theme-heading min-w-0 truncate text-sm font-bold">
                  {item.name}
                </h3>
              </div>
              {!isCompactHomeView && (
                <>
                  {item.description && (
                    <p data-test-id={`item-description-${item.id}`} className="theme-muted-text line-clamp-2 text-[11px] leading-snug">
                      {item.description}
                    </p>
                  )}

                  <div className="flex flex-wrap gap-1">
                    {item.tags.map(tag => (
                      <ItemTagChip key={tag} tag={tag} />
                    ))}
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {detailChips.map((chip) => (
                      <span
                        key={chip.key}
                        data-test-id={chip.testId}
                        className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
                      >
                        {chip.label}
                      </span>
                    ))}
                  </div>

                  <div className="theme-subtle-text flex flex-wrap gap-x-3 gap-y-1 border-t border-slate-50 pt-2 text-[10px] font-medium dark:border-slate-800">
                    <span>{formatHomePurchaseDate(item.purchaseDate)}</span>
                    <span data-test-id={`item-price-${item.id}`} className="text-slate-600 dark:text-slate-300">
                      {formatItemPurchasePrice(item.purchasePrice || 0, item.isPresent === true)}
                    </span>
                    {!item.isPresent && (
                      <span data-test-id={`item-monthly-cost-${item.id}`} className="text-slate-600 dark:text-slate-300">
                        ${realMonthlyCost.toFixed(2)}/mo
                      </span>
                    )}
                  </div>
                </>
              )}
            </div>
            </div>
          )
        })}
      </div>

      {searchFilteredItems.length === 0 && (
        <div data-test-id="empty-state" className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-20 text-center dark:border-slate-700">
          <p className="theme-subtle-text text-lg font-medium">
            {parsedSearchQuery.includeTerms.length === 0 && parsedSearchQuery.excludeTerms.length === 0
              ? 'No items found. Start by taking a photo!'
              : 'No items match your current filters and search.'}
          </p>
        </div>
      )}
    </section>
  )
}

export default HomeItemList
