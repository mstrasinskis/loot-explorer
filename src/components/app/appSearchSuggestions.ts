import type { Item } from '../../db';
import { ITEM_CATEGORIES, type ItemCategory } from '../../itemCategory';
import { ITEM_COLORS, type ItemColor } from '../../itemColor';
import { ITEM_SIZES, type ItemSize } from '../../itemSize';
import { ITEM_SIZE_DISPLAY_NAMES } from '../../labelConstants';
import {
  filterHomeItemsBySearch,
  normalizeFilterValue,
  parseSearchQuery,
  preprocessQuery,
} from '../../features/home/itemList/homeItemListUtils';

export type SearchChip =
  | { kind: 'category'; value: ItemCategory }
  | { kind: 'color'; value: ItemColor }
  | { kind: 'size'; value: ItemSize }
  | { kind: 'material'; value: string };

export type SearchSuggestion =
  | { type: 'all'; count: number }
  | { type: 'chips'; key: string; chips: SearchChip[] }
  | { type: 'item'; item: Item };

export type SearchActionSuggestion = Extract<SearchSuggestion, { type: 'all' | 'item' }>;

const SORTED_CATEGORY_KEYS = [...ITEM_CATEGORIES]
  .sort((left, right) => {
    if (left.key === 'other') return 1;
    if (right.key === 'other') return -1;
    return left.label.localeCompare(right.label);
  })
  .map(({ key }) => key as ItemCategory);

const CATEGORY_LABEL_BY_KEY = new Map(
  ITEM_CATEGORIES.map(({ key, label }) => [key, label.toLowerCase()]),
);

const getAvailableValues = (items: Item[]) => {
  const categories = new Set<ItemCategory>();
  const colors = new Set<ItemColor>();
  const sizes = new Set<ItemSize>();
  const materials = new Set<string>();

  for (const item of items) {
    categories.add(item.category);

    const color = normalizeFilterValue(item.color || '') as ItemColor;
    if (ITEM_COLORS.includes(color)) colors.add(color);

    const size = (item.size || '').toUpperCase() as ItemSize;
    if (ITEM_SIZES.includes(size)) sizes.add(size);

    const material = normalizeFilterValue(item.material || '');
    if (material) materials.add(material);
  }

  return { categories, colors, sizes, materials };
};

const getLastSearchTerm = (query: string): string => {
  const lastOrGroup = preprocessQuery(query).split(',').at(-1) ?? '';
  return lastOrGroup.split('&').at(-1)?.trim() ?? '';
};

const addCategorySuggestions = (
  suggestions: SearchSuggestion[],
  availableCategories: ReadonlySet<ItemCategory>,
  term: string,
) => {
  const categories = SORTED_CATEGORY_KEYS.filter(
    (key) =>
      availableCategories.has(key) &&
      (!term || key.includes(term) || (CATEGORY_LABEL_BY_KEY.get(key) ?? '').includes(term)),
  );

  if (categories.length > 0) {
    suggestions.push({
      type: 'chips',
      key: 'categories',
      chips: categories.map((value) => ({ kind: 'category', value })),
    });
  }
};

const addAttributeSuggestions = (
  suggestions: SearchSuggestion[],
  available: ReturnType<typeof getAvailableValues>,
  term: string,
) => {
  const colors = ITEM_COLORS.filter(
    (color) => available.colors.has(color) && (!term || color.includes(term)),
  );
  if (colors.length > 0) {
    suggestions.push({
      type: 'chips',
      key: 'colors',
      chips: colors.map((value) => ({ kind: 'color', value })),
    });
  }

  const sizes = ITEM_SIZES.filter(
    (size) =>
      available.sizes.has(size) &&
      (!term ||
        size.toLowerCase().includes(term) ||
        ITEM_SIZE_DISPLAY_NAMES[size].toLowerCase().includes(term)),
  );
  if (sizes.length > 0) {
    suggestions.push({
      type: 'chips',
      key: 'sizes',
      chips: sizes.map((value) => ({ kind: 'size', value })),
    });
  }

  const materials = [...available.materials]
    .sort()
    .filter((material) => !term || material.includes(term));
  if (materials.length > 0) {
    suggestions.push({
      type: 'chips',
      key: 'materials',
      chips: materials.map((value) => ({ kind: 'material', value })),
    });
  }
};

const getItemNameMatchTier = (item: Item, terms: string[]): number => {
  if (terms.length === 0) return 3;

  const name = normalizeFilterValue(item.name);
  if (terms.some((term) => name.startsWith(term))) return 0;

  const words = name.split(/\s+/);
  if (terms.some((term) => words.some((word) => word.startsWith(term)))) return 1;
  if (terms.some((term) => name.includes(term))) return 2;
  return 3;
};

export const buildSearchSuggestions = (query: string, items: Item[]): SearchSuggestion[] => {
  const trimmedQuery = query.trim();
  if (!trimmedQuery) return [];

  const normalizedQuery = preprocessQuery(trimmedQuery);
  const isAllQuery = normalizeFilterValue(normalizedQuery) === 'all';
  const parsedQuery = parseSearchQuery(trimmedQuery);
  const matchedItems = isAllQuery ? items : filterHomeItemsBySearch(items, parsedQuery);
  const suggestions: SearchSuggestion[] = [];

  if (matchedItems.length > 1) {
    suggestions.push({ type: 'all', count: matchedItems.length });
  }

  const available = getAvailableValues(items);
  const lastTerm = getLastSearchTerm(trimmedQuery);
  const isCategoryTerm = lastTerm.startsWith('#');
  const isAttributeTerm = lastTerm.startsWith('@');
  const isExclusionTerm = lastTerm.startsWith('-');
  const termWithoutPrefix =
    isCategoryTerm || isAttributeTerm || isExclusionTerm ? lastTerm.slice(1) : lastTerm;
  const normalizedTerm = normalizeFilterValue(termWithoutPrefix);

  if (isCategoryTerm) {
    addCategorySuggestions(suggestions, available.categories, normalizedTerm);
  } else if (isAttributeTerm) {
    addAttributeSuggestions(suggestions, available, normalizedTerm);
  } else if (normalizedTerm) {
    addCategorySuggestions(suggestions, available.categories, normalizedTerm);
    addAttributeSuggestions(suggestions, available, normalizedTerm);
  }

  if (matchedItems.length > 0 && matchedItems.length <= 50) {
    const nameTerms = parsedQuery.orGroups.flatMap(({ includeTerms }) => includeTerms);
    const sortedItems = [...matchedItems].sort((left, right) => {
      const tierDifference =
        getItemNameMatchTier(left, nameTerms) - getItemNameMatchTier(right, nameTerms);
      return tierDifference || right.purchaseDate - left.purchaseDate;
    });

    suggestions.push(...sortedItems.map((item) => ({ type: 'item' as const, item })));
  }

  return suggestions;
};

export const replaceLastSearchTerm = (query: string, chip: SearchChip): string => {
  const prefix = chip.kind === 'category' ? '#' : '@';
  const value = chip.kind === 'size' ? chip.value.toLowerCase() : chip.value;
  const orGroups = preprocessQuery(query).split(',');
  const precedingOrGroups = orGroups.slice(0, -1);
  const andTerms = (orGroups.at(-1) ?? '').split('&');
  const precedingAndTerms = andTerms.slice(0, -1);
  const selectedTerm = `${prefix}${value}`;
  const lastOrGroup =
    precedingAndTerms.length > 0
      ? `${precedingAndTerms.join('&').trimEnd()} & ${selectedTerm}`
      : selectedTerm;

  return precedingOrGroups.length > 0
    ? `${precedingOrGroups.join(',')}, ${lastOrGroup}`
    : lastOrGroup;
};

export const getPrimarySearchSuggestion = (
  suggestions: SearchSuggestion[],
): SearchActionSuggestion | undefined => {
  const allSuggestion = suggestions.find(
    (suggestion): suggestion is Extract<SearchSuggestion, { type: 'all' }> =>
      suggestion.type === 'all',
  );
  if (allSuggestion) return allSuggestion;

  return suggestions.find(
    (suggestion): suggestion is Extract<SearchSuggestion, { type: 'item' }> =>
      suggestion.type === 'item',
  );
};
