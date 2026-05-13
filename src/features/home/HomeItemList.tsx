import React from 'react';
import { LayoutDashboard, Table2 } from 'lucide-react';
import { MagnifyingGlassIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import type { ItemPhoto } from '../../db';
import { useHomeFiltersStore, useUserStore } from '../../store';
import { deleteItemWithPhoto, getAllItems, getItemPhotosByItemIds } from '../../itemStore';
import { resolveHomeItemViewMode } from '../../homeItemViewMode';
import HomeItemCard from './itemList/HomeItemCard';
import HomeItemTable from './itemList/HomeItemTable';
import HomeDashboard from './dashboard/HomeDashboard';
import { useAppDialog } from '../../hooks/useAppDialog';
import { ToggleGroup, ToggleGroupItem } from '../../components/ui/toggle-group';
import { Alert, AlertAction, AlertTitle } from '../../components/ui/alert';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import ItemCategoryChip from '../inventory/ItemCategoryChip';
import ColorSwatch from '../inventory/ColorSwatch';
import { ITEM_COLORS, type ItemColor } from '../../itemColor';
import { normalizeItemCategory } from '../../itemCategory';
import { ITEM_SIZES } from '../../itemSize';
import {
  createCostPerUseById,
  createMonthlyCostById,
  filterHomeItemsBySearch,
  getVisibleItemsLabel,
  parseSearchQuery,
} from './itemList/homeItemListUtils';
import { routes } from '../../routes';

const HomeItemList: React.FC = () => {
  const navigate = useNavigate();
  const { dialogNode, showConfirm } = useAppDialog();
  const items = useLiveQuery(() => getAllItems());
  const itemIds = React.useMemo(() => (items ?? []).map((item) => item.id), [items]);
  const itemIdsKey = React.useMemo(() => itemIds.join('|'), [itemIds]);
  const itemPhotos = useLiveQuery(async (): Promise<ItemPhoto[]> => {
    if (itemIds.length === 0) {
      return [];
    }

    return getItemPhotosByItemIds(itemIds);
  }, [itemIdsKey]);
  const { searchQuery, setSearchQuery, setSearchOpen, isGraveyardMode } = useHomeFiltersStore();
  const sourceItems = React.useMemo(() => {
    const all = items ?? [];
    return all.filter((item) => (isGraveyardMode ? item.isDead === true : item.isDead !== true));
  }, [items, isGraveyardMode]);
  const homeItemViewMode = useUserStore((state) => state.homeItemViewMode);
  const setHomeItemViewMode = useUserStore((state) => state.setHomeItemViewMode);
  const resolvedHomeItemViewMode = React.useMemo(
    () => resolveHomeItemViewMode(homeItemViewMode),
    [homeItemViewMode],
  );
  const isCompactHomeView = resolvedHomeItemViewMode === 'compact';
  const photoByItemId = React.useMemo(
    () =>
      new Map(
        (itemPhotos ?? []).map((photoRecord) => [
          photoRecord.itemId,
          photoRecord.thumbnail ?? photoRecord.photo,
        ]),
      ),
    [itemPhotos],
  );

  const deleteItem = async (id: string) => {
    await deleteItemWithPhoto(id);
  };

  const confirmDeleteItem = async (id: string) => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This removes the item and its photo from your collection.',
      variant: 'danger',
      confirmLabel: 'Delete',
    });

    if (shouldDelete) {
      await deleteItem(id);
    }
  };

  const parsedSearchQuery = React.useMemo(() => parseSearchQuery(searchQuery), [searchQuery]);

  const searchFilteredItems = React.useMemo(() => {
    return filterHomeItemsBySearch(sourceItems, parsedSearchQuery);
  }, [sourceItems, parsedSearchQuery]);

  const totalItemsCount = sourceItems.length;
  const visibleItemsCount = searchFilteredItems.length;
  const visibleItemsLabel = React.useMemo(
    () => getVisibleItemsLabel(visibleItemsCount, totalItemsCount),
    [visibleItemsCount, totalItemsCount],
  );
  const monthlyCostById = React.useMemo(() => {
    return createMonthlyCostById(searchFilteredItems);
  }, [searchFilteredItems]);
  const costPerUseById = React.useMemo(() => {
    return createCostPerUseById(searchFilteredItems);
  }, [searchFilteredItems]);

  return (
    <section data-test-id="home-item-list" data-home-view-mode={resolvedHomeItemViewMode}>
      <div className="mx-auto max-w-6xl space-y-4 px-4 pt-6 md:px-8">
        {searchQuery && (
          <div className="md:mx-auto md:w-1/2">
            <Alert className="cursor-pointer shadow-md" onClick={() => setSearchOpen(true)}>
              <MagnifyingGlassIcon className="size-5" aria-hidden="true" />
              <AlertTitle>
                <span className="flex flex-wrap items-center gap-1.5">
                  {searchQuery.split(',').flatMap((commaPart) => {
                    const trimmedCommaPart = commaPart.trim();
                    if (!trimmedCommaPart) return [] as React.ReactNode[];
                    const nodes: React.ReactNode[] = [];
                    trimmedCommaPart
                      .split('&')
                      .map((t) => t.trim())
                      .filter(Boolean)
                      .forEach((term, andIdx) => {
                        if (andIdx > 0) {
                          nodes.push(
                            <span
                              key={`${trimmedCommaPart}-sep-${term}`}
                              className="text-xs font-medium text-muted-foreground"
                            >
                              &amp;
                            </span>,
                          );
                        }
                        if (term.startsWith('#')) {
                          const categoryKey = term.slice(1).trim();
                          if (categoryKey)
                            nodes.push(
                              <ItemCategoryChip
                                key={`${trimmedCommaPart}-chip-${term}`}
                                category={normalizeItemCategory(categoryKey)}
                              />,
                            );
                        } else if (term.startsWith('@')) {
                          const atValue = term.slice(1).trim();
                          if (atValue) {
                            if (ITEM_COLORS.includes(atValue as ItemColor)) {
                              nodes.push(
                                <span
                                  key={`${trimmedCommaPart}-chip-${term}`}
                                  className="flex items-center gap-1 rounded-full border border-border bg-secondary px-2 py-0.5 text-xs font-medium"
                                >
                                  <ColorSwatch
                                    color={atValue as ItemColor}
                                    className="h-3 w-3 shrink-0"
                                  />
                                  <span className="capitalize">{atValue}</span>
                                </span>,
                              );
                            } else if (
                              ITEM_SIZES.includes(
                                atValue.toUpperCase() as (typeof ITEM_SIZES)[number],
                              )
                            ) {
                              nodes.push(
                                <Badge key={`${trimmedCommaPart}-chip-${term}`} variant="secondary">
                                  {atValue.toUpperCase()}
                                </Badge>,
                              );
                            } else {
                              nodes.push(
                                <Badge
                                  key={`${trimmedCommaPart}-chip-${term}`}
                                  variant="secondary"
                                  className="capitalize"
                                >
                                  {atValue}
                                </Badge>,
                              );
                            }
                          }
                        } else if (term.startsWith('-') && term.length > 1) {
                          nodes.push(
                            <Badge key={`${trimmedCommaPart}-chip-${term}`} variant="destructive">
                              {term}
                            </Badge>,
                          );
                        } else {
                          nodes.push(
                            <span key={`${trimmedCommaPart}-chip-${term}`} className="text-sm">
                              "{term}"
                            </span>,
                          );
                        }
                      });
                    return nodes;
                  })}
                </span>
              </AlertTitle>
              <AlertAction>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="size-7 text-primary hover:bg-primary/10 hover:text-primary"
                  onClick={(e) => {
                    e.stopPropagation();
                    setSearchQuery('');
                  }}
                  aria-label="Clear search"
                >
                  <XMarkIcon className="size-4" aria-hidden="true" />
                </Button>
              </AlertAction>
            </Alert>
          </div>
        )}

        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-2">
            <span data-test-id="filters-summary" className="theme-subtle-text text-sm font-medium">
              <span className="theme-muted-text">{visibleItemsLabel}</span>{' '}
              <span data-test-id="item-count-display">
                {visibleItemsCount}/{totalItemsCount}
              </span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <ToggleGroup
              type="single"
              data-test-id="home-view-mode-toggle"
              value={resolvedHomeItemViewMode}
              onValueChange={(value) => {
                if (value)
                  setHomeItemViewMode(value as 'compact' | 'standard' | 'dashboard' | 'table');
              }}
              variant="outline"
              size="sm"
              className="rounded-4xl border border-border overflow-hidden"
            >
              <ToggleGroupItem
                value="dashboard"
                aria-label="Dashboard view"
                className="rounded-none border-0 border-r border-border px-3 gap-1.5"
              >
                <LayoutDashboard className="size-4" />
                <span className="hidden md:inline text-xs font-semibold">Dashboard</span>
              </ToggleGroupItem>
              <ToggleGroupItem
                value="table"
                aria-label="Table view"
                className="rounded-none border-0 px-3 gap-1.5"
              >
                <Table2 className="size-4" />
                <span className="hidden md:inline text-xs font-semibold">Table</span>
              </ToggleGroupItem>
            </ToggleGroup>
          </div>
        </div>

        {resolvedHomeItemViewMode === 'table' ? (
          <HomeItemTable
            items={searchFilteredItems}
            photoByItemId={photoByItemId}
            costPerUseById={costPerUseById}
            onOpen={(id) => navigate(routes.inventoryItem(id))}
          />
        ) : resolvedHomeItemViewMode === 'dashboard' ? (
          <HomeDashboard
            visibleItems={searchFilteredItems}
            totalCount={totalItemsCount}
            photoByItemId={photoByItemId}
          />
        ) : (
          <div
            className={
              isCompactHomeView
                ? 'grid grid-cols-6 sm:grid-cols-12 md:grid-cols-16 lg:grid-cols-20 gap-2'
                : 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4'
            }
          >
            {searchFilteredItems.map((item) => (
              <HomeItemCard
                key={item.id}
                item={item}
                itemPhoto={photoByItemId.get(item.id)}
                isCompactHomeView={isCompactHomeView}
                monthlyOwnershipCost={monthlyCostById.get(item.id) ?? 0}
                costPerUse={costPerUseById.get(item.id) ?? 0}
                onOpen={(id) => navigate(routes.inventoryItem(id))}
                onDelete={(id) => {
                  void confirmDeleteItem(id);
                }}
              />
            ))}
          </div>
        )}

        {searchFilteredItems.length === 0 && (
          <div
            data-test-id="empty-state"
            className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-20 text-center dark:border-slate-700"
          >
            <p className="theme-subtle-text text-lg font-medium">
              {parsedSearchQuery.orGroups.length === 0 &&
              parsedSearchQuery.excludeTerms.length === 0
                ? 'No items found. Start by taking a photo!'
                : 'No items match your current filters and search.'}
            </p>
          </div>
        )}
      </div>
      {dialogNode}
    </section>
  );
};

export default HomeItemList;
