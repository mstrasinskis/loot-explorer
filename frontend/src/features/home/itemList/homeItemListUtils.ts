import type { CatalogQuery } from '../../../api/searchApi';
import { getItemCategoryDetails } from '../../../itemCategory';
import type { Item } from '../../../itemTypes';
import { ITEM_SIZES, type ItemSize } from '../../../itemSize';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../../itemPurchaseDate';
import {
  calculateCostPerUse,
  calculateMonthlyOwnershipCost,
  normalizeAnnualUpkeep,
} from '../../../utils/itemCostUtils';

const NAME_SORT_LOCALE_OPTIONS: Intl.CollatorOptions = { sensitivity: 'base' };

export type SortCriterion =
  | 'purchaseDate'
  | 'price'
  | 'monthlyOwnershipCost'
  | 'costPerUse'
  | 'weight';
export type SortDirection = 'asc' | 'desc';

const HOME_THUMBNAIL_SCALE_BY_SIZE: Record<ItemSize, number> = {
  XS: 0.4,
  S: 0.6,
  M: 0.9,
  L: 1,
  XL: 1,
};

const DEFAULT_HOME_THUMBNAIL_SCALE = HOME_THUMBNAIL_SCALE_BY_SIZE.M;

const ITEM_SIZE_SET: ReadonlySet<string> = new Set(ITEM_SIZES);

const compareNumbers = (left: number, right: number): number => {
  if (left === right) {
    return 0;
  }

  return left < right ? -1 : 1;
};

const isItemSize = (value: string): value is ItemSize => ITEM_SIZE_SET.has(value);

export const getHomeThumbnailScale = (size: unknown): number => {
  if (typeof size !== 'string') {
    return DEFAULT_HOME_THUMBNAIL_SCALE;
  }

  const normalizedSize = size.toUpperCase();
  if (!isItemSize(normalizedSize)) {
    return DEFAULT_HOME_THUMBNAIL_SCALE;
  }

  return HOME_THUMBNAIL_SCALE_BY_SIZE[normalizedSize];
};

export { formatItemAge } from '../../../utils/itemAgeUtils';

export const createMonthlyCostById = (items: Item[]): Map<string, number> => {
  const result = new Map<string, number>();
  for (const item of items) {
    if (item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE) continue;
    result.set(
      item.id,
      calculateMonthlyOwnershipCost(
        item.purchasePrice || 0,
        item.purchaseDate,
        normalizeAnnualUpkeep(item.annualUpkeep),
      ),
    );
  }
  return result;
};

export const createCostPerUseById = (items: Item[]): Map<string, number> => {
  const result = new Map<string, number>();
  for (const item of items) {
    if (item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE) continue;
    if (item.annualUsageFrequency === 0) continue;
    result.set(
      item.id,
      calculateCostPerUse(
        item.purchasePrice || 0,
        item.purchaseDate,
        normalizeAnnualUpkeep(item.annualUpkeep),
        item.annualUsageFrequency,
      ),
    );
  }
  return result;
};

export const sortHomeItems = (
  items: Item[],
  monthlyCostById: ReadonlyMap<string, number>,
  costPerUseById: ReadonlyMap<string, number>,
  sortCriterion: SortCriterion,
  sortDirection: SortDirection,
): Item[] => {
  const sorted = [...items];

  sorted.sort((left, right) => {
    const leftMonthlyCost = monthlyCostById.get(left.id) ?? 0;
    const rightMonthlyCost = monthlyCostById.get(right.id) ?? 0;
    const leftCostPerUse = costPerUseById.get(left.id) ?? 0;
    const rightCostPerUse = costPerUseById.get(right.id) ?? 0;

    const leftWeight =
      left.weight > 0
        ? left.weight
        : sortDirection === 'asc'
          ? Number.POSITIVE_INFINITY
          : Number.NEGATIVE_INFINITY;
    const rightWeight =
      right.weight > 0
        ? right.weight
        : sortDirection === 'asc'
          ? Number.POSITIVE_INFINITY
          : Number.NEGATIVE_INFINITY;

    let primaryComparison = 0;
    switch (sortCriterion) {
      case 'purchaseDate':
        primaryComparison = compareNumbers(left.purchaseDate, right.purchaseDate);
        break;
      case 'price':
        primaryComparison = compareNumbers(left.purchasePrice || 0, right.purchasePrice || 0);
        break;
      case 'monthlyOwnershipCost':
        primaryComparison = compareNumbers(leftMonthlyCost, rightMonthlyCost);
        break;
      case 'costPerUse':
        primaryComparison = compareNumbers(leftCostPerUse, rightCostPerUse);
        break;
      case 'weight':
        primaryComparison = compareNumbers(leftWeight, rightWeight);
        break;
      default:
        primaryComparison = 0;
    }

    if (primaryComparison !== 0) {
      return sortDirection === 'asc' ? primaryComparison : -primaryComparison;
    }

    let tieBreakerComparison = 0;
    switch (sortCriterion) {
      case 'price':
      case 'monthlyOwnershipCost':
      case 'costPerUse':
        tieBreakerComparison = compareNumbers(right.purchaseDate, left.purchaseDate);
        break;
      case 'weight':
        tieBreakerComparison = compareNumbers(left.purchasePrice || 0, right.purchasePrice || 0);
        break;
      case 'purchaseDate':
        tieBreakerComparison = compareNumbers(right.purchasePrice || 0, left.purchasePrice || 0);
        break;
      default:
        tieBreakerComparison = 0;
    }

    if (tieBreakerComparison !== 0) {
      return tieBreakerComparison;
    }

    const nameComparison = left.name.localeCompare(right.name, undefined, NAME_SORT_LOCALE_OPTIONS);
    if (nameComparison !== 0) {
      return nameComparison;
    }

    return left.id.localeCompare(right.id);
  });

  return sorted;
};

// The number of results, then what the search applied beyond its words, such as
// "3 results · Clothing · blue".
export const formatSearchSummary = (resultCount: number, query: CatalogQuery | null): string =>
  [
    `${resultCount} ${resultCount === 1 ? 'result' : 'results'}`,
    ...(query?.categories.map((category) => getItemCategoryDetails(category).label) ?? []),
    ...(query?.colors ?? []),
    ...(query?.container ? [`in ${query.container}`] : []),
    ...(query?.similarTo ? [`like ${query.similarTo}`] : []),
  ].join(' · ');
