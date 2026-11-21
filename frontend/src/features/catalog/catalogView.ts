import { ITEM_CATEGORIES, type ItemCategory } from '../../item/itemCategory';
import { ITEM_MARKS, type ItemMark } from '../../item/itemMark';
import type { Item } from '../../item/itemTypes';

export const CATALOG_SORTS = [
  { value: 'newest', label: 'Newest first' },
  { value: 'name', label: 'Name, A to Z' },
  { value: 'price', label: 'Price, highest first' },
  { value: 'least-used', label: 'Least used first' },
] as const;

export type CatalogSort = (typeof CATALOG_SORTS)[number]['value'];

/**
 * What the catalog page shows: the things whose text has every word of the search, of a category
 * and with a mark.
 */
export type CatalogView = {
  query: string;
  category: ItemCategory | null;
  mark: ItemMark | null;
  sort: CatalogSort;
};

const DEFAULT_CATALOG_VIEW: CatalogView = { query: '', category: null, mark: null, sort: 'newest' };

// The names in the page's query string
const QUERY_PARAM = 'q';
const CATEGORY_PARAM = 'category';
const MARK_PARAM = 'mark';
const SORT_PARAM = 'sort';

const isCategory = (value: string | null): value is ItemCategory =>
  ITEM_CATEGORIES.includes(value as ItemCategory);

const isMark = (value: string | null): value is ItemMark => ITEM_MARKS.includes(value as ItemMark);

const isSort = (value: string | null): value is CatalogSort =>
  CATALOG_SORTS.some((sort) => sort.value === value);

/** The view in the page's query string, with the defaults for what it lacks or does not know. */
export const readCatalogView = (params: URLSearchParams): CatalogView => {
  const category = params.get(CATEGORY_PARAM);
  const mark = params.get(MARK_PARAM);
  const sort = params.get(SORT_PARAM);
  return {
    query: params.get(QUERY_PARAM) ?? '',
    category: isCategory(category) ? category : null,
    mark: isMark(mark) ? mark : null,
    sort: isSort(sort) ? sort : DEFAULT_CATALOG_VIEW.sort,
  };
};

/** The view as the page's query string, without the defaults. */
export const catalogViewParams = (view: CatalogView): URLSearchParams => {
  const params = new URLSearchParams();
  if (view.query !== '') params.set(QUERY_PARAM, view.query);
  if (view.category !== null) params.set(CATEGORY_PARAM, view.category);
  if (view.mark !== null) params.set(MARK_PARAM, view.mark);
  if (view.sort !== DEFAULT_CATALOG_VIEW.sort) params.set(SORT_PARAM, view.sort);
  return params;
};

/** The search's words, so that "blue jacket" finds a thing whose name or notes hold both. */
const searchWords = (query: string): string[] =>
  query.toLocaleLowerCase().split(/\s+/).filter(Boolean);

const searchText = (item: Item): string =>
  [item.name, ...item.functions.map(({ text }) => text), ...item.notes.map(({ text }) => text)]
    .join('\n')
    .toLocaleLowerCase();

const byName = (a: Item, b: Item) =>
  a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' });

// A thing never used is the least used of all.
const daysBetweenUses = (item: Item) =>
  item.daysBetweenUses === 0 ? Number.POSITIVE_INFINITY : item.daysBetweenUses;

const COMPARE: Record<CatalogSort, (a: Item, b: Item) => number> = {
  newest: (a, b) => b.creationTime - a.creationTime || byName(a, b),
  name: byName,
  price: (a, b) => b.purchasePrice - a.purchasePrice || byName(a, b),
  'least-used': (a, b) => daysBetweenUses(b) - daysBetweenUses(a) || byName(a, b),
};

/** The things that the view shows, in its order. */
export const viewItems = (items: Item[], view: CatalogView): Item[] => {
  const words = searchWords(view.query);
  return items
    .filter((item) => {
      if (view.category !== null && item.category !== view.category) return false;
      if (view.mark !== null && item.mark !== view.mark) return false;
      const text = searchText(item);
      return words.every((word) => text.includes(word));
    })
    .sort(COMPARE[view.sort]);
};

/** How many things have each mark, in the marks' order, those with none left out. */
export const markCounts = (items: Item[]): [ItemMark, number][] =>
  ITEM_MARKS.map((mark): [ItemMark, number] => [
    mark,
    items.filter((item) => item.mark === mark).length,
  ]).filter(([, count]) => count > 0);

/** How many things each category holds, in the categories' order, those with none left out. */
export const categoryCounts = (items: Item[]): [ItemCategory, number][] =>
  ITEM_CATEGORIES.map((category): [ItemCategory, number] => [
    category,
    items.filter((item) => item.category === category).length,
  ]).filter(([, count]) => count > 0);
