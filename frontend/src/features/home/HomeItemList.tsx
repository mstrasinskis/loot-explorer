import React from 'react';
import { Search, Table2, X } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useUserStore } from '../../store';
import { useAllItems, useItemSearch } from '../../itemQueries';
import { MAX_SEARCH_QUERY_LENGTH } from '../../api/searchApi';
import { resolveHomeItemViewMode } from '../../homeItemViewMode';
import type { Item } from '../../itemTypes';
import HomeItemCard from './itemList/HomeItemCard';
import HomeItemTable from './itemList/HomeItemTable';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Toggle } from '../../components/ui/toggle';
import LoadError from '../../components/app/LoadError';
import {
  createCostPerUseById,
  createMonthlyCostById,
  formatSearchSummary,
} from './itemList/homeItemListUtils';
import {
  getItemListSearchQuery,
  ITEM_PAGE_STATE_FROM_LIST,
  toItemListState,
} from './itemListHistory';
import { routes } from '../../routes';

const HomeItemList: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const searchQuery = getItemListSearchQuery(location.state);
  const [draftQuery, setDraftQuery] = React.useState(searchQuery ?? '');
  const { data: items, error, isError, isFetching, refetch } = useAllItems();
  const search = useItemSearch(searchQuery);
  const visibleItems = React.useMemo(() => items ?? [], [items]);
  // Mapped from the item cache, so that an item deleted meanwhile drops out
  const searchResults = React.useMemo(() => {
    if (!items || !search.data) return undefined;
    const itemsById = new Map(items.map((item) => [item.id, item]));
    return search.data.itemIds.flatMap((itemId) => itemsById.get(itemId) ?? []);
  }, [items, search.data]);
  const homeItemViewMode = useUserStore((state) => state.homeItemViewMode);
  const setHomeItemViewMode = useUserStore((state) => state.setHomeItemViewMode);
  const resolvedHomeItemViewMode = React.useMemo(
    () => resolveHomeItemViewMode(homeItemViewMode),
    [homeItemViewMode],
  );
  const isCompactHomeView = resolvedHomeItemViewMode === 'compact';

  const monthlyCostById = React.useMemo(() => {
    return createMonthlyCostById(visibleItems);
  }, [visibleItems]);
  const costPerUseById = React.useMemo(() => {
    return createCostPerUseById(visibleItems);
  }, [visibleItems]);

  const showSearch = (query: string | null) => {
    setDraftQuery(query ?? '');
    navigate(location.pathname, {
      replace: true,
      state: query === null ? null : toItemListState(query),
    });
  };
  const openItem = (id: string) =>
    navigate(routes.inventoryItem(id), { state: ITEM_PAGE_STATE_FROM_LIST });

  const renderItems = (shownItems: Item[]) =>
    resolvedHomeItemViewMode === 'table' ? (
      <HomeItemTable
        // A new search starts in rank order, without the previous sort.
        key={searchQuery ?? undefined}
        items={shownItems}
        costPerUseById={costPerUseById}
        onOpen={openItem}
      />
    ) : (
      <div
        className={
          isCompactHomeView
            ? 'grid grid-cols-6 sm:grid-cols-12 md:grid-cols-16 lg:grid-cols-20 gap-2'
            : 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4'
        }
      >
        {shownItems.map((item) => (
          <HomeItemCard
            key={item.id}
            item={item}
            itemPhoto={item.thumbnail}
            isCompactHomeView={isCompactHomeView}
            monthlyOwnershipCost={monthlyCostById.get(item.id) ?? 0}
            costPerUse={costPerUseById.get(item.id) ?? 0}
            onOpen={openItem}
          />
        ))}
      </div>
    );

  return (
    <section data-test-id="home-item-list" data-home-view-mode={resolvedHomeItemViewMode}>
      <div className="mx-auto max-w-6xl space-y-4 px-4 pt-6 md:px-8">
        {/* It searches on submit, not while typing, because each search makes two model calls. */}
        <search>
          <form
            data-test-id="item-search-form"
            className="flex items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              const query = draftQuery.trim();
              if (query !== '') showSearch(query);
            }}
          >
            <Input
              type="search"
              data-test-id="item-search-input"
              value={draftQuery}
              onChange={(event) => setDraftQuery(event.target.value)}
              maxLength={MAX_SEARCH_QUERY_LENGTH}
              enterKeyHint="search"
              placeholder="Search your items"
              aria-label="Search your items"
            />
            <Button
              type="submit"
              data-test-id="item-search-submit"
              disabled={draftQuery.trim() === ''}
            >
              <Search aria-hidden="true" />
              Search
            </Button>
          </form>
        </search>

        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-2">
            <span data-test-id="filters-summary" className="theme-subtle-text text-sm font-medium">
              {searchQuery === null
                ? items && (
                    <span data-test-id="item-count-display">
                      {items.length} {items.length === 1 ? 'item' : 'items'}
                    </span>
                  )
                : searchResults && (
                    <span data-test-id="item-search-summary">
                      {formatSearchSummary(searchResults.length, search.data?.query ?? null)}
                    </span>
                  )}
            </span>
            {searchQuery !== null && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                data-test-id="item-search-clear"
                onClick={() => showSearch(null)}
              >
                <X aria-hidden="true" />
                Clear
              </Button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <Toggle
              data-test-id="home-view-mode-toggle"
              pressed={resolvedHomeItemViewMode === 'table'}
              onPressedChange={(pressed) => {
                setHomeItemViewMode(pressed ? 'table' : 'standard');
              }}
              variant="outline"
              size="sm"
              aria-label="Toggle table view"
            >
              <Table2 aria-hidden="true" />
              <span className="hidden text-xs font-semibold md:inline">Table</span>
            </Toggle>
          </div>
        </div>

        {items === undefined ? (
          isError && !isFetching ? (
            <LoadError
              error={error}
              message="Couldn't load the items."
              onRetry={() => void refetch()}
              testId="home-items-load-error"
            />
          ) : (
            <div className="theme-muted-text p-8 text-center font-bold animate-pulse">
              Loading...
            </div>
          )
        ) : searchQuery === null ? (
          renderItems(visibleItems)
        ) : searchResults === undefined ? (
          search.isError && !search.isFetching ? (
            <LoadError
              error={search.error}
              message="Couldn't search the items."
              onRetry={() => void search.refetch()}
              testId="item-search-error"
            />
          ) : (
            <div className="theme-muted-text p-8 text-center font-bold animate-pulse">
              Searching...
            </div>
          )
        ) : searchResults.length === 0 ? (
          <div
            data-test-id="item-search-no-results"
            className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-20 text-center dark:border-slate-700"
          >
            <p className="theme-subtle-text text-lg font-medium">No items match your search.</p>
          </div>
        ) : (
          renderItems(searchResults)
        )}

        {searchQuery === null && items?.length === 0 && (
          <div
            data-test-id="empty-state"
            className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-20 text-center dark:border-slate-700"
          >
            <p className="theme-subtle-text text-lg font-medium">
              No items found. Start by taking a photo!
            </p>
          </div>
        )}
      </div>
    </section>
  );
};

export default HomeItemList;
