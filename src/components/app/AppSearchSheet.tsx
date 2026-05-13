import React from 'react';
import { useNavigate } from 'react-router-dom';
import { MagnifyingGlassIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { useLiveQuery } from 'dexie-react-hooks';
import { cn } from '@/lib/utils';
import { getAllItems } from '../../itemStore';
import { useHomeFiltersStore } from '../../store';
import {
  filterHomeItemsBySearch,
  normalizeFilterValue,
  parseSearchQuery,
  preprocessQuery,
} from '../../features/home/itemList/homeItemListUtils';
import { ITEM_COLORS, type ItemColor } from '../../itemColor';
import { ITEM_SIZES, type ItemSize } from '../../itemSize';
import { ITEM_SIZE_DISPLAY_NAMES } from '../../labelConstants';
import { ITEM_CATEGORIES, type ItemCategory } from '../../itemCategory';
import { Drawer, DrawerContent, DrawerTitle } from '../ui/drawer';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Badge } from '../ui/badge';
import ColorSwatch from '../../features/inventory/ColorSwatch';
import ItemCategoryChip from '../../features/inventory/ItemCategoryChip';
import type { Item } from '../../db';
import { routes } from '../../routes';

// ── Category suggestion helpers ──────────────────────────────────────────────
const SORTED_CATEGORY_KEYS: ItemCategory[] = [...ITEM_CATEGORIES]
  .sort((a, b) => {
    if (a.key === 'other') return 1;
    if (b.key === 'other') return -1;
    return a.label.localeCompare(b.label);
  })
  .map((c) => c.key as ItemCategory);

const CATEGORY_LABEL_MAP = new Map(ITEM_CATEGORIES.map((c) => [c.key, c.label.toLowerCase()]));

// ── Suggestion types ────────────────────────────────────────────────────────
type SuggestionAll = { type: 'all'; count: number };
type SuggestionCategoryGroup = { type: 'category-group'; categories: ItemCategory[] };
type SuggestionColorGroup = { type: 'color-group'; colors: ItemColor[] };
type SuggestionSizeGroup = { type: 'size-group'; sizes: ItemSize[] };
type SuggestionMaterialGroup = { type: 'material-group'; materials: string[] };
type SuggestionItem = { type: 'item'; item: Item };

type ChipGroup =
  | SuggestionCategoryGroup
  | SuggestionColorGroup
  | SuggestionSizeGroup
  | SuggestionMaterialGroup;

type Suggestion = SuggestionAll | ChipGroup | SuggestionItem;

function isChipGroup(s: Suggestion): s is ChipGroup {
  return (
    s.type === 'category-group' ||
    s.type === 'color-group' ||
    s.type === 'size-group' ||
    s.type === 'material-group'
  );
}

function getGroupLength(s: ChipGroup): number {
  switch (s.type) {
    case 'category-group':
      return s.categories.length;
    case 'color-group':
      return s.colors.length;
    case 'size-group':
      return s.sizes.length;
    case 'material-group':
      return s.materials.length;
  }
}

function getChipInsertValue(s: ChipGroup, chipIdx: number): { prefix: string; value: string } {
  switch (s.type) {
    case 'category-group':
      return { prefix: '#', value: s.categories[chipIdx] };
    case 'color-group':
      return { prefix: '@', value: s.colors[chipIdx] };
    case 'size-group':
      return { prefix: '@', value: s.sizes[chipIdx].toLowerCase() };
    case 'material-group':
      return { prefix: '@', value: s.materials[chipIdx] };
  }
}

function getSuggestionKey(s: Suggestion): string {
  switch (s.type) {
    case 'all':
      return 'all';
    case 'category-group':
      return 'category-group';
    case 'color-group':
      return 'color-group';
    case 'size-group':
      return 'size-group';
    case 'material-group':
      return 'material-group';
    case 'item':
      return `item:${s.item.id}`;
  }
}

// ── Component ────────────────────────────────────────────────────────────────
type AppSearchSheetProps = { open: boolean; onClose: () => void };

const AppSearchSheet: React.FC<AppSearchSheetProps> = ({ open, onClose }) => {
  const navigate = useNavigate();
  const [query, setQuery] = React.useState('');
  const [selectedIndex, setSelectedIndex] = React.useState(-1);
  const [_selectedChipIndex, setSelectedChipIndex] = React.useState(0);

  const inputRef = React.useRef<HTMLInputElement>(null);
  const suggestionRefs = React.useRef<(HTMLButtonElement | null)[]>([]);
  // chipRefsMap[suggestionIndex][chipIndex]
  const chipRefsMap = React.useRef<Map<number, (HTMLButtonElement | null)[]>>(new Map());

  const allItems = useLiveQuery(() => getAllItems()) ?? [];
  const { searchQuery: activeSearchQuery, setSearchQuery } = useHomeFiltersStore();

  React.useEffect(() => {
    if (open) {
      setQuery(activeSearchQuery);
      setSelectedIndex(-1);
      setSelectedChipIndex(0);
      chipRefsMap.current.clear();
    }
  }, [open, activeSearchQuery]); // eslint-disable-line react-hooks/exhaustive-deps

  React.useEffect(() => {
    if (open) {
      const timer = setTimeout(() => {
        const input = inputRef.current;
        if (!input) return;
        input.focus();
        const len = input.value.length;
        input.setSelectionRange(len, len);
      }, 80);
      return () => clearTimeout(timer);
    }
  }, [open]);

  // ── Derived data ────────────────────────────────────────────────────────────
  const availableColors = React.useMemo(() => {
    const set = new Set<ItemColor>();
    for (const item of allItems) {
      const c = normalizeFilterValue(item.color || '') as ItemColor;
      if (ITEM_COLORS.includes(c)) set.add(c);
    }
    return set;
  }, [allItems]);

  const availableSizes = React.useMemo(() => {
    const set = new Set<ItemSize>();
    for (const item of allItems) {
      const s = (item.size || '').toUpperCase() as ItemSize;
      if (ITEM_SIZES.includes(s)) set.add(s);
    }
    return set;
  }, [allItems]);

  const availableMaterials = React.useMemo(() => {
    const set = new Set<string>();
    for (const item of allItems) {
      const m = normalizeFilterValue(item.material || '');
      if (m) set.add(m);
    }
    return set;
  }, [allItems]);

  const availableCategories = React.useMemo(() => {
    const set = new Set<ItemCategory>();
    for (const item of allItems) set.add(item.category);
    return set;
  }, [allItems]);

  // ── Suggestions ─────────────────────────────────────────────────────────────
  const suggestions = React.useMemo((): Suggestion[] => {
    const raw = query.trim();
    if (!raw) return [];

    const trimmed = preprocessQuery(raw);
    const isAllQuery = normalizeFilterValue(trimmed) === 'all';
    const parsedQuery = parseSearchQuery(raw);
    const matchedItems = isAllQuery ? allItems : filterHomeItemsBySearch(allItems, parsedQuery);
    const result: Suggestion[] = [];

    if (matchedItems.length > 1) result.push({ type: 'all', count: matchedItems.length });

    // Suggestions are driven by the last term the user is actively typing — the
    // final AND-term in the final OR-group. Everything before it is already
    // committed and drives the match count shown in the "all" row.
    const commaParts = trimmed.split(',');
    const lastCommaPart = commaParts[commaParts.length - 1];
    const andParts = lastCommaPart.split('&');
    const lastPart = andParts[andParts.length - 1].trim();

    // Detect which prefix the user typed: # → category, @ → color/size/material, - → exclusion.
    const isTagTerm = lastPart.startsWith('#'); // "tag" name is legacy; now drives category suggestions
    const isAtTerm = lastPart.startsWith('@');
    const isExclusionTerm = lastPart.startsWith('-');

    // Text after the prefix, used to filter the relevant chip group.
    const tagSearchValue = isTagTerm ? normalizeFilterValue(lastPart.slice(1).trim()) : '';
    const atSearchValue = isAtTerm ? normalizeFilterValue(lastPart.slice(1).trim()) : '';
    // For bare terms (no prefix), the whole last part drives cross-type suggestions.
    const bareCurrentTerm =
      isTagTerm || isAtTerm
        ? lastPart.slice(1).trim()
        : isExclusionTerm
          ? lastPart.slice(1).trim()
          : lastPart;
    const normalizedTerm = normalizeFilterValue(bareCurrentTerm);

    if (isTagTerm) {
      const categories = SORTED_CATEGORY_KEYS.filter(
        (key) =>
          availableCategories.has(key) &&
          (!tagSearchValue ||
            key.includes(tagSearchValue) ||
            (CATEGORY_LABEL_MAP.get(key) ?? '').includes(tagSearchValue)),
      );
      if (categories.length > 0) result.push({ type: 'category-group', categories });
    } else if (isAtTerm) {
      const colors = ITEM_COLORS.filter(
        (c) => availableColors.has(c) && (!atSearchValue || c.includes(atSearchValue)),
      );
      if (colors.length > 0) result.push({ type: 'color-group', colors });

      const sizes = ITEM_SIZES.filter(
        (s) =>
          availableSizes.has(s) &&
          (!atSearchValue ||
            s.toLowerCase().includes(atSearchValue) ||
            ITEM_SIZE_DISPLAY_NAMES[s].toLowerCase().includes(atSearchValue)),
      );
      if (sizes.length > 0) result.push({ type: 'size-group', sizes });

      const materials = Array.from(availableMaterials)
        .sort()
        .filter((m) => !atSearchValue || m.includes(atSearchValue));
      if (materials.length > 0) result.push({ type: 'material-group', materials });
    } else if (normalizedTerm) {
      const categories = SORTED_CATEGORY_KEYS.filter(
        (key) =>
          availableCategories.has(key) &&
          (key.includes(normalizedTerm) ||
            (CATEGORY_LABEL_MAP.get(key) ?? '').includes(normalizedTerm)),
      );
      if (categories.length > 0) result.push({ type: 'category-group', categories });

      const colors = ITEM_COLORS.filter(
        (c) => availableColors.has(c) && c.includes(normalizedTerm),
      );
      if (colors.length > 0) result.push({ type: 'color-group', colors });

      const sizes = ITEM_SIZES.filter(
        (s) =>
          availableSizes.has(s) &&
          (s.toLowerCase().includes(normalizedTerm) ||
            ITEM_SIZE_DISPLAY_NAMES[s].toLowerCase().includes(normalizedTerm)),
      );
      if (sizes.length > 0) result.push({ type: 'size-group', sizes });

      const materials = Array.from(availableMaterials)
        .sort()
        .filter((m) => m.includes(normalizedTerm));
      if (materials.length > 0) result.push({ type: 'material-group', materials });
    }

    // Show individual item results when the match set is small enough to be useful.
    // Sort by name relevance first, then by purchase date (newest first) within each tier:
    //   tier 0 — name starts with a search term,       e.g. "jack" → "Jacket"
    //   tier 1 — a word in the name starts with a term, e.g. "jack" → "Blue Jacket"
    //   tier 2 — name contains the term anywhere,       e.g. "jack" → "Cracker Jack"
    //   tier 3 — match was in other fields only (description, tags, color, …)
    if (matchedItems.length > 0 && matchedItems.length <= 50) {
      const nameTerms = parsedQuery.orGroups.flatMap((g) => g.includeTerms);
      const nameTier = (item: Item): number => {
        if (nameTerms.length === 0) return 3;
        const name = normalizeFilterValue(item.name);
        if (nameTerms.some((t) => name.startsWith(t))) return 0;
        const words = name.split(/\s+/);
        if (nameTerms.some((t) => words.some((w) => w.startsWith(t)))) return 1;
        if (nameTerms.some((t) => name.includes(t))) return 2;
        return 3;
      };
      const sorted = [...matchedItems].sort((a, b) => {
        const tierDiff = nameTier(a) - nameTier(b);
        if (tierDiff !== 0) return tierDiff;
        return b.purchaseDate - a.purchaseDate;
      });
      for (const item of sorted) result.push({ type: 'item', item });
    }

    return result;
  }, [query, allItems, availableColors, availableSizes, availableMaterials, availableCategories]);

  // ── Helpers ─────────────────────────────────────────────────────────────────
  const handleClose = React.useCallback(() => {
    setQuery('');
    setSelectedIndex(-1);
    setSelectedChipIndex(0);
    onClose();
  }, [onClose]);

  // Replaces the last AND-term in the last OR-group with the chosen chip value,
  // leaving all preceding OR-groups and AND-terms untouched.
  const activateChip = React.useCallback(
    (prefix: string, value: string) => {
      const commaParts = preprocessQuery(query).split(',');
      const precedingCommaParts = commaParts.slice(0, -1);
      const lastCommaPart = commaParts[commaParts.length - 1];
      const andParts = lastCommaPart.split('&');
      const precedingAndParts = andParts.slice(0, -1);
      const newLastAnd = prefix + value;
      const newLastCommaPart =
        precedingAndParts.length > 0
          ? `${precedingAndParts.join('&').trimEnd()} & ${newLastAnd}`
          : newLastAnd;
      setQuery(
        precedingCommaParts.length > 0
          ? `${precedingCommaParts.join(',')}, ${newLastCommaPart}`
          : newLastCommaPart,
      );
      setSelectedIndex(-1);
      setSelectedChipIndex(0);
      requestAnimationFrame(() => {
        const input = inputRef.current;
        if (!input) return;
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      });
    },
    [query],
  );

  const focusSuggestionAt = React.useCallback(
    (index: number, fromBelow = false) => {
      if (index < 0) {
        setSelectedIndex(-1);
        inputRef.current?.focus();
        return;
      }
      if (index >= suggestions.length) return;
      const s = suggestions[index];
      if (isChipGroup(s)) {
        const chipIdx = fromBelow ? getGroupLength(s) - 1 : 0;
        setSelectedIndex(index);
        setSelectedChipIndex(chipIdx);
        chipRefsMap.current.get(index)?.[chipIdx]?.focus();
      } else {
        setSelectedIndex(index);
        suggestionRefs.current[index]?.focus();
      }
    },
    [suggestions],
  );

  const handleActivate = React.useCallback(
    (suggestion: Suggestion) => {
      switch (suggestion.type) {
        case 'all': {
          const isAllQuery = normalizeFilterValue(query.trim()) === 'all';
          setSearchQuery(isAllQuery ? '' : query.trim());
          navigate(routes.inventory);
          break;
        }
        case 'item':
          navigate(routes.inventoryItem(suggestion.item.id));
          break;
        default:
          return;
      }
      handleClose();
    },
    [query, setSearchQuery, navigate, handleClose],
  );

  // ── Keyboard handlers ────────────────────────────────────────────────────────
  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      focusSuggestionAt(0);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const itemSuggestion = suggestions.find((s) => s.type === 'item');
      const allSuggestion = suggestions.find((s) => s.type === 'all');
      if (itemSuggestion && !allSuggestion) handleActivate(itemSuggestion);
      else if (allSuggestion) handleActivate(allSuggestion);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      handleClose();
    }
  };

  const handleSuggestionKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      focusSuggestionAt(index + 1);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      focusSuggestionAt(index - 1, true);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      handleClose();
    }
  };

  const handleChipKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    group: ChipGroup,
    groupIndex: number,
    chipIdx: number,
  ) => {
    const total = getGroupLength(group);
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      if (chipIdx < total - 1) {
        setSelectedChipIndex(chipIdx + 1);
        chipRefsMap.current.get(groupIndex)?.[chipIdx + 1]?.focus();
      }
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      if (chipIdx > 0) {
        setSelectedChipIndex(chipIdx - 1);
        chipRefsMap.current.get(groupIndex)?.[chipIdx - 1]?.focus();
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      focusSuggestionAt(groupIndex - 1, true);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      focusSuggestionAt(groupIndex + 1);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      handleClose();
    }
  };

  // ── Chip rendering ──────────────────────────────────────────────────────────
  const renderChip = (group: ChipGroup, chipIdx: number) => {
    switch (group.type) {
      case 'category-group':
        return <ItemCategoryChip category={group.categories[chipIdx]} />;
      case 'color-group': {
        const color = group.colors[chipIdx];
        return (
          <span className="flex items-center gap-1 rounded-full border border-border bg-secondary px-2 py-0.5 text-xs font-medium">
            <ColorSwatch color={color} className="h-3 w-3 shrink-0" />
            <span className="capitalize">{color}</span>
          </span>
        );
      }
      case 'size-group':
        return <Badge variant="secondary">{group.sizes[chipIdx]}</Badge>;
      case 'material-group':
        return (
          <Badge variant="secondary" className="capitalize">
            {group.materials[chipIdx]}
          </Badge>
        );
    }
  };

  // ── Suggestion row rendering ─────────────────────────────────────────────────
  const renderSuggestionContent = (suggestion: SuggestionAll | SuggestionItem) => {
    switch (suggestion.type) {
      case 'all':
        return (
          <>
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10">
              <MagnifyingGlassIcon className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            </span>
            <span className="text-sm">
              Found <span className="font-semibold text-primary">{suggestion.count}</span> item
              {suggestion.count !== 1 ? 's' : ''}
            </span>
          </>
        );
      case 'item':
        return (
          <>
            <Avatar size="sm">
              <AvatarImage src={suggestion.item.thumbnail} alt={suggestion.item.name} />
              <AvatarFallback>{suggestion.item.name.slice(0, 2).toUpperCase()}</AvatarFallback>
            </Avatar>
            <span className="truncate text-sm font-medium">{suggestion.item.name}</span>
          </>
        );
    }
  };

  // ── Render ───────────────────────────────────────────────────────────────────
  return (
    <Drawer
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) handleClose();
      }}
      direction="top"
    >
      <DrawerContent aria-describedby={undefined}>
        <DrawerTitle className="sr-only">Search</DrawerTitle>
        <div className="flex flex-col">
          <div className="flex items-center gap-2 px-4 py-3">
            <MagnifyingGlassIcon
              className="h-5 w-5 shrink-0 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setSelectedIndex(-1);
              }}
              onKeyDown={handleInputKeyDown}
              placeholder="Search… # category, @ color/size/material, comma OR, -exclude"
              className="flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
              aria-label="Search"
              autoComplete="off"
              spellCheck={false}
            />
            {query && (
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  setSelectedIndex(-1);
                  inputRef.current?.focus();
                }}
                className="rounded-full p-0.5 text-muted-foreground transition-colors hover:text-foreground"
                aria-label="Clear search"
              >
                <XMarkIcon className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>

          {suggestions.length > 0 && (
            <div className="max-h-[55vh] overflow-y-auto border-t border-border pb-2">
              {suggestions.map((suggestion, index) => {
                if (isChipGroup(suggestion)) {
                  return (
                    <div
                      key={getSuggestionKey(suggestion)}
                      className="flex flex-wrap gap-1.5 px-4 py-2.5"
                    >
                      {Array.from({ length: getGroupLength(suggestion) }).map((_, chipIdx) => {
                        const { prefix, value } = getChipInsertValue(suggestion, chipIdx);
                        return (
                          <button
                            key={value}
                            ref={(el) => {
                              if (!chipRefsMap.current.has(index))
                                chipRefsMap.current.set(index, []);
                              const arr = chipRefsMap.current.get(index);
                              if (arr) arr[chipIdx] = el;
                            }}
                            type="button"
                            className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                            onClick={() => activateChip(prefix, value)}
                            onKeyDown={(e) => handleChipKeyDown(e, suggestion, index, chipIdx)}
                            onFocus={() => {
                              setSelectedIndex(index);
                              setSelectedChipIndex(chipIdx);
                            }}
                          >
                            {renderChip(suggestion, chipIdx)}
                          </button>
                        );
                      })}
                    </div>
                  );
                }

                return (
                  <button
                    key={getSuggestionKey(suggestion)}
                    ref={(el) => {
                      suggestionRefs.current[index] = el;
                    }}
                    type="button"
                    className={cn(
                      'flex w-full items-center gap-3 px-4 py-2.5 text-left outline-none transition-colors hover:bg-accent focus:bg-accent',
                      selectedIndex === index && 'bg-accent',
                    )}
                    onClick={() => handleActivate(suggestion)}
                    onKeyDown={(e) => handleSuggestionKeyDown(e, index)}
                    onFocus={() => setSelectedIndex(index)}
                  >
                    {renderSuggestionContent(suggestion)}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </DrawerContent>
    </Drawer>
  );
};

export default AppSearchSheet;
