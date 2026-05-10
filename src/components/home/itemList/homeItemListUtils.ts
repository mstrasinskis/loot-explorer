import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency';
import type { Item } from '../../../db';
import { normalizeItemCategory } from '../../../itemCategory';
import { ITEM_SIZES, getItemSizeSearchTerms, type ItemSize } from '../../../itemSize';
import { normalizeItemColor } from '../../../itemColor';
import { PRESENT_SEARCH_TEXT } from '../../../itemPresent';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../../itemPurchaseDate';
import {
  calculateCostPerUse,
  calculateMonthlyOwnershipCost,
  normalizeAnnualUpkeep,
} from '../../../utils/itemCostUtils';

export const normalizeFilterValue = (value: string): string => value.trim().toLowerCase();

const NAME_SORT_LOCALE_OPTIONS: Intl.CollatorOptions = { sensitivity: 'base' };

export type TermClause = {
  includeTerms: string[];
  categoryTerms: string[]; // # prefix: exact match against item category key or label
  atTerms: string[]; // @ prefix: exact match against color, material, or size
};

export type ParsedSearchQuery = {
  excludeTerms: string[]; // global: always applied regardless of OR group
  orGroups: TermClause[]; // item matches if it satisfies ALL terms in ANY group (OR of ANDs)
};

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

const VISIBLE_ITEMS_RATIO_LABELS = [
  { minRatio: 1, label: 'All stuff' },
  { minRatio: 0.75, label: 'Most stuff' },
  { minRatio: 0.4, label: 'Some stuff' },
  { minRatio: 0.000001, label: 'A little' },
  { minRatio: 0, label: 'Nothing' },
] as const;

const compareNumbers = (left: number, right: number): number => {
  if (left === right) {
    return 0;
  }

  return left < right ? -1 : 1;
};

const isItemSize = (value: string): value is ItemSize => ITEM_SIZE_SET.has(value);

// Builds the full-text index string for an item used by includeTerms substring matching.
// Numeric fields (price, upkeep, weight) are localized so "1,200" matches the user's
// formatted input. Category and color are handled separately via exact-match paths, but
// are intentionally excluded here to avoid substring collisions (e.g. "home" matching
// "household" via a plain substring hit).
const buildItemSearchText = (item: Item): string => {
  const localizedPurchasePrice = Number.isFinite(item.purchasePrice)
    ? item.purchasePrice.toLocaleString()
    : '';
  const localizedWeight =
    typeof item.weight === 'number' && Number.isFinite(item.weight)
      ? item.weight.toLocaleString()
      : '';
  const localizedAnnualUpkeep = Number.isFinite(item.annualUpkeep)
    ? item.annualUpkeep.toLocaleString()
    : '';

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
    .join(' ');
};

// Canonicalize natural-language operators into , (OR) and & (AND) so the
// parser only has to deal with two separators.
//
// "jacket or bag"   → "jacket,bag"
// "jacket bag"      → "jacket,bag"       (spaces = OR)
// "red and leather" → "red&leather"
// "#or"             → "#or"              (prefix protects the keyword)
// "sandor"          → "sandor"           (word-boundary guards prevent false matches)
export const preprocessQuery = (value: string): string =>
  value
    .replace(/(?<![#@\w])or(?!\w)/gi, ',') // word "or"  → OR separator
    .replace(/(?<![#@\w])and(?!\w)/gi, '&') // word "and" → AND separator
    .replace(/\s*,\s*/g, ',') // trim spaces around existing commas
    .replace(/\s*&\s*/g, '&') // trim spaces around existing ampersands
    .replace(/\s+/g, ',') // remaining spaces → OR separator
    .replace(/,+/g, ',') // collapse consecutive commas
    .replace(/^,+|,+$/g, ''); // strip leading/trailing commas

// Parse a search query string into a structured form.
//
// Syntax:
//   ,  or  space  or  "or"  — OR:  item must satisfy at least one group
//   &  or  "and"            — AND: all terms in a group must match
//   #category               — exact category match, e.g. "#electronics"
//   @attr                   — exact match against color/size/material, e.g. "@blue", "@xl"
//   -term                   — global exclusion (applied before OR groups), e.g. "-leather"
//
// Examples:
//   "jacket bag"             → items matching "jacket" OR "bag"
//   "red and leather"        → items matching both "red" AND "leather"
//   "jacket, #electronics"   → items matching "jacket" OR in category "electronics"
//   "red @xl"                → items matching "red" OR sized XL
//   "jacket and #clothing"   → items matching "jacket" AND in category "clothing"
//   "-leather jacket"        → items matching "jacket" but never containing "leather"
export const parseSearchQuery = (value: string): ParsedSearchQuery => {
  const excludeTerms: string[] = [];
  const orGroups: TermClause[] = [];

  // Each comma-separated part becomes one OR group.
  for (const commaPart of preprocessQuery(value)
    .split(',')
    .map(normalizeFilterValue)
    .filter((p) => p !== '')) {
    const clause: TermClause = { includeTerms: [], categoryTerms: [], atTerms: [] };

    // Each &-separated term within the group must match (AND logic).
    for (const andTerm of commaPart
      .split('&')
      .map((t) => t.trim())
      .filter((t) => t !== '')) {
      if (andTerm.startsWith('#')) {
        // #category — exact match against item category key
        const categoryValue = andTerm.slice(1).trim();
        if (categoryValue) clause.categoryTerms.push(categoryValue);
      } else if (andTerm.startsWith('@')) {
        // @attr — exact match against color, size, or material
        const atValue = andTerm.slice(1).trim();
        if (atValue) clause.atTerms.push(atValue);
      } else if (andTerm.startsWith('-') && andTerm.length > 1 && andTerm[1] !== ' ') {
        // -term — global exclusion; the leading space guard avoids "- foo" being an exclusion
        excludeTerms.push(andTerm.slice(1));
      } else {
        // Plain text — substring match across all item fields
        clause.includeTerms.push(andTerm);
      }
    }

    if (
      clause.includeTerms.length > 0 ||
      clause.categoryTerms.length > 0 ||
      clause.atTerms.length > 0
    ) {
      orGroups.push(clause);
    }
  }

  return { excludeTerms, orGroups };
};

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

export const getVisibleItemsLabel = (visibleCount: number, totalCount: number): string => {
  const visibleRatio = totalCount === 0 ? 0 : visibleCount / totalCount;
  const matchingLabel = VISIBLE_ITEMS_RATIO_LABELS.reduce<
    (typeof VISIBLE_ITEMS_RATIO_LABELS)[number] | null
  >((bestMatch, currentMatch) => {
    if (visibleRatio < currentMatch.minRatio) {
      return bestMatch;
    }

    if (!bestMatch || currentMatch.minRatio > bestMatch.minRatio) {
      return currentMatch;
    }

    return bestMatch;
  }, null);

  return matchingLabel?.label ?? 'Nothing';
};

export { formatItemAge } from '../../../utils/itemAgeUtils';

// Filter items against a parsed search query.
//
// An item passes when:
//   1. It does NOT contain any excludeTerms in its full search text.
//   2. It satisfies AT LEAST ONE orGroup (OR logic across groups).
//
// A group is satisfied when ALL of its terms match (AND logic within a group):
//   - includeTerms:    substring match anywhere in the item's combined search text
//                      (name, description, tags, color, size, material, price, …)
//   - categoryTerms:   exact match against the item's category key
//   - atTerms:         exact match against color, material, or size (including aliases)
//
// Examples with query "red jacket, #electronics":
//   "Red Jacket"  + category:clothing     → passes group 1 (red ∩ jacket in text)
//   "iPhone"      + category:electronics  → passes group 2 (#electronics exact match)
//   "Blue Shirt"  + category:clothing     → fails both groups → excluded
export const filterHomeItemsBySearch = (
  items: Item[],
  parsedSearchQuery: ParsedSearchQuery,
): Item[] => {
  const { excludeTerms, orGroups } = parsedSearchQuery;
  if (excludeTerms.length === 0 && orGroups.length === 0) {
    return items;
  }

  return items.filter((item) => {
    const itemSearchText = buildItemSearchText(item);

    if (excludeTerms.some((term) => itemSearchText.includes(term))) return false;
    if (orGroups.length === 0) return true;

    const itemCategory = normalizeFilterValue(normalizeItemCategory(item.category));

    return orGroups.some((clause) => {
      if (
        clause.includeTerms.length > 0 &&
        !clause.includeTerms.every((term) => itemSearchText.includes(term))
      )
        return false;
      // categoryTerms uses exact key match, not substring, to prevent "#home" from
      // accidentally matching items whose description contains the word "home".
      if (
        clause.categoryTerms.length > 0 &&
        !clause.categoryTerms.every((cat) => itemCategory === cat)
      )
        return false;
      if (
        clause.atTerms.length > 0 &&
        !clause.atTerms.every(
          (term) =>
            normalizeFilterValue(item.color || '') === term ||
            normalizeFilterValue(item.material || '') === term ||
            // Size is tested both as its key ("xl") and its display name ("extra large")
            // so "@extra large" and "@xl" are equivalent.
            (item.size || '').toLowerCase() === term ||
            getItemSizeSearchTerms(item.size).map(normalizeFilterValue).includes(term),
        )
      )
        return false;
      return true;
    });
  });
};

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
      typeof left.weight === 'number' && Number.isFinite(left.weight)
        ? left.weight
        : sortDirection === 'asc'
          ? Number.POSITIVE_INFINITY
          : Number.NEGATIVE_INFINITY;
    const rightWeight =
      typeof right.weight === 'number' && Number.isFinite(right.weight)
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
