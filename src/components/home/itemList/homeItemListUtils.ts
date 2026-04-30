import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency'
import type { Item } from '../../../db'
import { ITEM_SIZES, getItemSizeSearchTerms, type ItemSize } from '../../../itemSize'
import { normalizeItemColor } from '../../../itemColor'
import { PRESENT_SEARCH_TEXT } from '../../../itemPresent'
import { calculateCostPerUse, calculateMonthlyOwnershipCost, normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'

export const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()

const NAME_SORT_LOCALE_OPTIONS: Intl.CollatorOptions = { sensitivity: 'base' }

export type ParsedSearchQuery = {
  includeTerms: string[]
  excludeTerms: string[]
}

export type SortCriterion = 'purchaseDate' | 'price' | 'monthlyOwnershipCost' | 'costPerUse' | 'weight'
export type SortDirection = 'asc' | 'desc'

const HOME_THUMBNAIL_SCALE_BY_SIZE: Record<ItemSize, number> = {
  XS: 0.4,
  S: 0.6,
  M: 0.9,
  L: 1,
  XL: 1,
}

const DEFAULT_HOME_THUMBNAIL_SCALE = HOME_THUMBNAIL_SCALE_BY_SIZE.M

const ITEM_SIZE_SET: ReadonlySet<string> = new Set(ITEM_SIZES)

const VISIBLE_ITEMS_RATIO_LABELS = [
  { minRatio: 1, label: 'All stuff' },
  { minRatio: 0.75, label: 'Most stuff' },
  { minRatio: 0.4, label: 'Some stuff' },
  { minRatio: 0.000001, label: 'A little' },
  { minRatio: 0, label: 'Nothing' },
] as const

const compareNumbers = (left: number, right: number): number => {
  if (left === right) {
    return 0
  }

  return left < right ? -1 : 1
}

const isItemSize = (value: string): value is ItemSize => ITEM_SIZE_SET.has(value)

const buildItemSearchText = (item: Item): string => {
  const localizedPurchasePrice = Number.isFinite(item.purchasePrice)
    ? item.purchasePrice.toLocaleString()
    : ''
  const localizedWeight = typeof item.weight === 'number' && Number.isFinite(item.weight)
    ? item.weight.toLocaleString()
    : ''
  const localizedAnnualUpkeep = Number.isFinite(item.annualUpkeep)
    ? item.annualUpkeep.toLocaleString()
    : ''

  return [
    item.name,
    item.owner,
    item.description,
    ...getItemSizeSearchTerms(item.size),
    item.tags.join(' '),
    normalizeItemColor(item.color),
    item.material,
    getAnnualUsageFrequencyLabel(item.annualUsageFrequency),
    localizedPurchasePrice,
    localizedAnnualUpkeep,
    localizedWeight,
    item.isPresent ? PRESENT_SEARCH_TEXT : '',
  ]
    .map((value) => normalizeFilterValue(value || ''))
    .join(' ')
}

export const parseSearchQuery = (value: string): ParsedSearchQuery => {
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

export const getHomeThumbnailScale = (size: unknown): number => {
  if (typeof size !== 'string') {
    return DEFAULT_HOME_THUMBNAIL_SCALE
  }

  const normalizedSize = size.toUpperCase()
  if (!isItemSize(normalizedSize)) {
    return DEFAULT_HOME_THUMBNAIL_SCALE
  }

  return HOME_THUMBNAIL_SCALE_BY_SIZE[normalizedSize]
}

export const getVisibleItemsLabel = (visibleCount: number, totalCount: number): string => {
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

export const formatHomePurchaseDate = (timestamp: number): string => {
  return new Date(timestamp).toLocaleDateString()
}

export const filterHomeItems = (
  items: Item[],
  deselectedTags: readonly string[],
  deselectedMaterials: readonly string[],
  deselectedColors: readonly string[],
  deselectedSizes: readonly ItemSize[],
): Item[] => {
  return items.filter((item) => {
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
}

export const filterHomeItemsBySearch = (
  items: Item[],
  parsedSearchQuery: ParsedSearchQuery,
): Item[] => {
  const { includeTerms, excludeTerms } = parsedSearchQuery
  if (includeTerms.length === 0 && excludeTerms.length === 0) {
    return items
  }

  return items.filter((item) => {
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
}

export const createMonthlyCostById = (items: Item[]): Map<string, number> => {
  return new Map(
    items.map((item) => [
      item.id,
      calculateMonthlyOwnershipCost(item.purchasePrice || 0, item.purchaseDate, normalizeAnnualUpkeep(item.annualUpkeep)),
    ])
  )
}

export const createCostPerUseById = (items: Item[]): Map<string, number> => {
  return new Map(
    items.map((item) => [
      item.id,
      calculateCostPerUse(
        item.purchasePrice || 0,
        item.purchaseDate,
        normalizeAnnualUpkeep(item.annualUpkeep),
        item.annualUsageFrequency,
        undefined,
        item.usageHistory,
      ),
    ])
  )
}

export const sortHomeItems = (
  items: Item[],
  monthlyCostById: ReadonlyMap<string, number>,
  costPerUseById: ReadonlyMap<string, number>,
  sortCriterion: SortCriterion,
  sortDirection: SortDirection,
): Item[] => {
  const sorted = [...items]

  sorted.sort((left, right) => {
    const leftMonthlyCost = monthlyCostById.get(left.id) ?? 0
    const rightMonthlyCost = monthlyCostById.get(right.id) ?? 0
    const leftCostPerUse = costPerUseById.get(left.id) ?? 0
    const rightCostPerUse = costPerUseById.get(right.id) ?? 0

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
      case 'monthlyOwnershipCost':
        primaryComparison = compareNumbers(leftMonthlyCost, rightMonthlyCost)
        break
      case 'costPerUse':
        primaryComparison = compareNumbers(leftCostPerUse, rightCostPerUse)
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
      case 'monthlyOwnershipCost':
      case 'costPerUse':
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
}
