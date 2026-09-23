import React from 'react';
import { Table2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import type { ItemPhoto } from '../../db';
import { useHomeFiltersStore, useUserStore } from '../../store';
import { deleteItemWithPhoto, getAllItems, getItemPhotosByItemIds } from '../../itemStore';
import { resolveHomeItemViewMode } from '../../homeItemViewMode';
import HomeItemCard from './itemList/HomeItemCard';
import HomeItemTable from './itemList/HomeItemTable';
import { useAppDialog } from '../../hooks/useAppDialog';
import { Toggle } from '../../components/ui/toggle';
import { createCostPerUseById, createMonthlyCostById } from './itemList/homeItemListUtils';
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
  const isGraveyardMode = useHomeFiltersStore((state) => state.isGraveyardMode);
  const visibleItems = React.useMemo(() => {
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

  const monthlyCostById = React.useMemo(() => {
    return createMonthlyCostById(visibleItems);
  }, [visibleItems]);
  const costPerUseById = React.useMemo(() => {
    return createCostPerUseById(visibleItems);
  }, [visibleItems]);

  return (
    <section data-test-id="home-item-list" data-home-view-mode={resolvedHomeItemViewMode}>
      <div className="mx-auto max-w-6xl space-y-4 px-4 pt-6 md:px-8">
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex items-center gap-2">
            <span data-test-id="filters-summary" className="theme-subtle-text text-sm font-medium">
              <span data-test-id="item-count-display">
                {visibleItems.length} {visibleItems.length === 1 ? 'item' : 'items'}
              </span>
            </span>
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

        {resolvedHomeItemViewMode === 'table' ? (
          <HomeItemTable
            items={visibleItems}
            photoByItemId={photoByItemId}
            costPerUseById={costPerUseById}
            onOpen={(id) => navigate(routes.inventoryItem(id))}
          />
        ) : (
          <div
            className={
              isCompactHomeView
                ? 'grid grid-cols-6 sm:grid-cols-12 md:grid-cols-16 lg:grid-cols-20 gap-2'
                : 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4'
            }
          >
            {visibleItems.map((item) => (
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

        {visibleItems.length === 0 && (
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
      {dialogNode}
    </section>
  );
};

export default HomeItemList;
