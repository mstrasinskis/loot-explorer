import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import { db, type Item } from '../db'
import { ITEM_SIZES, type ItemSize } from '../itemSize'
import { useHomeFiltersStore } from '../store'
import HomeFiltersBox from './HomeFiltersBox'
import { calculateRealMonthlyCost } from '../utils/itemCostUtils'
import ColorSwatch from './ColorSwatch'
import { normalizeItemColor } from '../itemColor'

const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()
const NAME_SORT_LOCALE_OPTIONS: Intl.CollatorOptions = { sensitivity: 'base' }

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

const compareNumbers = (left: number, right: number): number => {
  if (left === right) {
    return 0
  }

  return left < right ? -1 : 1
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
    item.size,
    item.tags.join(' '),
    normalizeItemColor(item.color),
    item.material,
    localizedPurchasePrice,
    localizedWeight,
  ]
    .map((value) => normalizeFilterValue(value || ''))
    .join(' ')
}

const HomeItemList: React.FC = () => {
  const navigate = useNavigate()
  const items = useLiveQuery(() => db.items.toArray())
  const sourceItems = items ?? []
  const {
    isFiltersCollapsed,
    searchQuery,
    setFiltersCollapsed,
    setSearchQuery,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  } = useHomeFiltersStore()
  const [sortCriterion, setSortCriterion] = React.useState<SortCriterion>('purchaseDate')
  const [sortDirection, setSortDirection] = React.useState<SortDirection>('desc')

  const deleteItem = async (id: string) => {
    await db.items.delete(id)
  }

  const filterSelectionSummary = React.useMemo(() => {
    const tagOptions = Array.from(
      new Set(
        sourceItems.flatMap((item) => item.tags.map(normalizeFilterValue).filter((tag) => tag !== ''))
      )
    )
    const materialOptions = Array.from(
      new Set(
        sourceItems
          .map((item) => normalizeFilterValue(item.material || ''))
          .filter((material) => material !== '')
      )
    )
    const colorOptions = Array.from(
      new Set(sourceItems.map((item) => normalizeItemColor(item.color)))
    )
    const sizeOptions = Array.from(
      new Set(
        sourceItems
          .map((item) => (item.size || '').toUpperCase())
          .filter((size): size is ItemSize => isItemSize(size))
      )
    )

    const selectedTagsCount = tagOptions.filter((tag) => !deselectedTags.includes(tag)).length
    const selectedMaterialsCount = materialOptions.filter((material) => !deselectedMaterials.includes(material)).length
    const selectedColorsCount = colorOptions.filter((color) => !deselectedColors.includes(color)).length
    const selectedSizesCount = sizeOptions.filter((size) => !deselectedSizes.includes(size)).length

    const selectedCount = selectedTagsCount + selectedMaterialsCount + selectedColorsCount + selectedSizesCount
    const totalCount = tagOptions.length + materialOptions.length + colorOptions.length + sizeOptions.length

    return { selectedCount, totalCount }
  }, [sourceItems, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes])

  const filteredItems = React.useMemo(() => {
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
  }, [sourceItems, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes])

  const normalizedSearchQuery = React.useMemo(
    () => normalizeFilterValue(searchQuery),
    [searchQuery]
  )

  const searchFilteredItems = React.useMemo(() => {
    if (normalizedSearchQuery === '') {
      return filteredItems
    }

    return filteredItems.filter((item) => buildItemSearchText(item).includes(normalizedSearchQuery))
  }, [filteredItems, normalizedSearchQuery])

  const totalItemsCount = sourceItems.length
  const visibleItemsCount = searchFilteredItems.length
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
    <section className="space-y-6">
      <div className="flex items-stretch gap-3">
        <div className="relative flex-1">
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
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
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
            className="w-full rounded-2xl border border-slate-200 bg-white py-3 pl-10 pr-10 text-sm font-medium text-slate-700 shadow-sm transition-all placeholder:text-slate-400 focus:border-slate-300 focus:outline-none focus:ring-4 focus:ring-slate-100"
          />
          {searchQuery !== '' && (
            <button
              type="button"
              data-test-id="home-search-clear"
              onClick={() => setSearchQuery('')}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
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

        <button
          type="button"
          data-test-id="home-filters-toggle"
          aria-expanded={!isFiltersCollapsed}
          onClick={() => setFiltersCollapsed(!isFiltersCollapsed)}
          className="inline-flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition-all hover:bg-slate-50 focus:outline-none focus:ring-4 focus:ring-slate-100"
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
            <path d="M3 6h18" />
            <path d="M6 12h12" />
            <path d="M10 18h4" />
          </svg>
          <span className="hidden sm:inline">Filters</span>
          <span data-test-id="home-filters-selected-count" className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-bold text-slate-600">
            {filterSelectionSummary.selectedCount}/{filterSelectionSummary.totalCount}
          </span>
        </button>
      </div>

      {!isFiltersCollapsed && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <button
            type="button"
            aria-label="Close filters"
            data-test-id="home-filters-backdrop"
            onClick={() => setFiltersCollapsed(true)}
            className="absolute inset-0 bg-slate-900/35 backdrop-blur-[1px]"
          />
          <aside
            data-test-id="home-filters-drawer"
            className="relative z-10 h-full w-full max-w-md border-l border-slate-200 bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-slate-800">Filters</h3>
                <p className="text-xs font-medium text-slate-500">
                  Selected {filterSelectionSummary.selectedCount} of {filterSelectionSummary.totalCount}
                </p>
              </div>
              <button
                type="button"
                data-test-id="home-filters-close"
                onClick={() => setFiltersCollapsed(true)}
                aria-label="Close filters"
                className="rounded-full p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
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
            </div>

            <div className="h-[calc(100%-73px)] overflow-y-auto p-4">
              <HomeFiltersBox items={sourceItems} />
            </div>
          </aside>
        </div>
      )}

      <div className="flex justify-between items-center gap-3">
        <div className="flex items-baseline gap-2">
          <span data-test-id="filters-summary" className="text-sm font-medium text-slate-400">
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
            className="h-9 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-200"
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
            className="h-9 w-9 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 transition-colors flex items-center justify-center"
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

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
        {sortedItems.map(item => {
          const realMonthlyCost = monthlyCostById.get(item.id) ?? calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate)
          const thumbnailScale = getHomeThumbnailScale(item.size)
          const thumbnailDimension = `${thumbnailScale * 100}%`

          return (
            <div
              key={item.id}
              onClick={() => navigate(`/item/${item.id}`)}
              data-test-id={`item-card-${item.id}`}
              className="group bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden hover:shadow-md transition-all duration-300 cursor-pointer active:scale-95"
            >
            <div className="aspect-square relative overflow-hidden p-2">
              <div className="w-full h-full flex items-center justify-center">
                <div
                  className="relative rounded-full overflow-hidden"
                  style={{ width: thumbnailDimension, height: thumbnailDimension }}
                >
                  {item.photo ? (
                    <img
                      src={item.photo}
                      alt={item.name}
                      className="w-full h-full object-cover rounded-full group-hover:scale-105 transition-transform duration-500"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-slate-300 rounded-full bg-slate-200">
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
                className="absolute top-2 right-2 p-2 bg-white/90 hover:bg-red-500 hover:text-white rounded-full shadow-sm opacity-0 group-hover:opacity-100 transition-all duration-200"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="p-3 space-y-2">
              <h3 data-test-id={`item-name-${item.id}`} className="font-bold text-slate-800 truncate text-sm">{item.name}</h3>
              {item.description && (
                <p data-test-id={`item-description-${item.id}`} className="text-[11px] text-slate-500 line-clamp-2 leading-snug">
                  {item.description}
                </p>
              )}

              <div className="flex flex-wrap gap-1">
                {item.tags.map(tag => (
                  <span key={tag} className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded-md uppercase font-bold tracking-wider">
                    {tag}
                  </span>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-y-1 gap-x-2 text-[10px] border-t border-slate-50 pt-2">
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Size</span>
                  <span data-test-id={`item-size-${item.id}`} className="text-slate-700 font-semibold truncate">{item.size || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Color</span>
                  <span
                    data-test-id={`item-color-${item.id}`}
                    aria-label={normalizeItemColor(item.color)}
                    className="inline-flex pt-0.5"
                  >
                    <ColorSwatch color={item.color} />
                  </span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Material</span>
                  <span className="text-slate-700 font-semibold truncate capitalize">{item.material || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Weight</span>
                  <span data-test-id={`item-weight-${item.id}`} className="text-slate-700 font-semibold">{item.weight ? `${item.weight} kg` : 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Price</span>
                  <span data-test-id={`item-price-${item.id}`} className="text-slate-700 font-semibold">${item.purchasePrice?.toFixed(2) || '0.00'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Monthly</span>
                  <span data-test-id={`item-monthly-cost-${item.id}`} className="text-slate-700 font-semibold">
                    ${realMonthlyCost.toFixed(2)}/mo
                  </span>
                </div>
              </div>

              <div className="text-[9px] text-slate-300 font-medium pt-1">
                {new Date(item.purchaseDate).toLocaleDateString()}
              </div>
            </div>
            </div>
          )
        })}
      </div>

      {searchFilteredItems.length === 0 && (
        <div data-test-id="empty-state" className="text-center py-20 bg-white rounded-3xl border-2 border-dashed border-slate-200">
          <p className="text-slate-400 font-medium text-lg">
            {normalizedSearchQuery === ''
              ? 'No items found. Start by taking a photo!'
              : 'No items match your current filters and search.'}
          </p>
        </div>
      )}
    </section>
  )
}

export default HomeItemList
