import React from 'react';
import { flushSync } from 'react-dom';
import { useParams, useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import {
  ChevronLeftIcon,
  ChevronRightIcon,
  PencilIcon,
  PhotoIcon,
} from '@heroicons/react/24/outline';
import { Shovel } from 'lucide-react';
import type { Item } from '../../db';
import { getAnnualUsageFrequencyLabel } from '../../annualUsageFrequency';
import { calculateCostPerUse, normalizeAnnualUpkeep } from '../../utils/itemCostUtils';
import { formatItemAge } from '../../utils/itemAgeUtils';
import ItemCategoryChip from './ItemCategoryChip';
import ItemColorChip from './ItemColorChip';
import ItemMaterialChip from './ItemMaterialChip';
import ItemDimensionsChip from './ItemDimensionsChip';
import ItemWeightChip from './ItemWeightChip';
import {
  deleteItemWithPhoto,
  getAllItems,
  getItemById,
  getItemPhoto,
  retireItem,
  resurrectItem,
  saveItemWithPhoto,
} from '../../itemStore';
import { useHomeFiltersStore } from '../../store';
import { filterHomeItemsBySearch, parseSearchQuery } from '../home/itemList/homeItemListUtils';
import { useAppDialog } from '../../hooks/useAppDialog';
import { MoneyAmount } from '../../components/MoneyIcon';
import { useUserStore } from '../../store';
import { Button } from '../../components/ui/button';
import BasicSectionDialog from './sections/BasicSectionDialog';
import CostUsageSectionDialog from './sections/CostUsageSectionDialog';
import PhysicalSectionDialog from './sections/PhysicalSectionDialog';
import PhotoEditDialog from './PhotoEditDialog';
import { rotateOrientation } from '../../itemOrientation';
import { routes } from '../../routes';

type SectionId = 'basic' | 'cost' | 'physical';
type ItemNavigationDirection = 'prev' | 'next';
type PreloadedItemDetail = {
  id: string;
  item: Item | null;
  photo: string | null;
};

const ITEM_DETAIL_PRESENT_PRICE_LABEL = '🎁 Present';

const PageBlock: React.FC<{ alt?: boolean; testId?: string; children: React.ReactNode }> = ({
  alt,
  testId,
  children,
}) => (
  <section data-test-id={testId} className={alt ? 'bg-muted/40' : ''}>
    <div className="mx-auto grid max-w-6xl grid-cols-12 gap-8 px-4 pb-8 md:px-8 md:pb-12">
      {children}
    </div>
  </section>
);

const ContentSection: React.FC<{
  title: string;
  onEdit?: () => void;
  editTestId?: string;
  testId?: string;
  className?: string;
  children: React.ReactNode;
}> = ({ title, onEdit, editTestId, testId, className, children }) => (
  <div data-test-id={testId} className={className}>
    <div className="mb-3 flex items-center justify-between">
      <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">{title}</h2>
      {onEdit && (
        <Button type="button" variant="ghost" size="sm" onClick={onEdit} data-test-id={editTestId}>
          <PencilIcon className="h-4 w-4" aria-hidden="true" />
          <span>Edit</span>
        </Button>
      )}
    </div>
    {children}
  </div>
);

const Field: React.FC<{ label: React.ReactNode; value: React.ReactNode; testId: string; capitalize?: boolean }> = ({
  label,
  value,
  testId,
  capitalize = true,
}) => (
  <div className="space-y-1">
    <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">
      {label}
    </span>
    <p
      data-test-id={testId}
      className={`theme-heading font-bold md:text-2xl ${capitalize ? 'capitalize' : ''}`}
    >
      {value ?? 'N/A'}
    </p>
  </div>
);

const ItemDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [preloadedItemDetail, setPreloadedItemDetail] = React.useState<PreloadedItemDetail | null>(
    null,
  );
  const [fallbackAnimationDirection, setFallbackAnimationDirection] =
    React.useState<ItemNavigationDirection | null>(null);
  const queriedItem = useLiveQuery(async () => getItemById(id || ''), [id]);
  const queriedItemPhoto = useLiveQuery(async () => getItemPhoto(id || ''), [id]);
  const allItems = useLiveQuery(() => getAllItems(), []);
  const { searchQuery, isGraveyardMode } = useHomeFiltersStore();
  const rate = useUserStore((s) => s.moneyConversionRate);
  const matchingPreloadedItemDetail = preloadedItemDetail?.id === id ? preloadedItemDetail : null;
  const item =
    queriedItem === undefined && matchingPreloadedItemDetail
      ? matchingPreloadedItemDetail.item
      : queriedItem;

  console.log('item', item);
  const loadedItemPhoto =
    queriedItemPhoto === undefined ? undefined : (queriedItemPhoto?.photo ?? null);
  const itemPhoto =
    queriedItemPhoto === undefined && matchingPreloadedItemDetail
      ? matchingPreloadedItemDetail.photo
      : loadedItemPhoto;

  const visibleItems = React.useMemo(() => {
    if (!allItems) return [];
    const deadFiltered = allItems.filter((i) =>
      isGraveyardMode ? i.isDead === true : i.isDead !== true,
    );
    return filterHomeItemsBySearch(deadFiltered, parseSearchQuery(searchQuery));
  }, [allItems, searchQuery, isGraveyardMode]);

  const currentIndex = React.useMemo(
    () => visibleItems.findIndex((i) => i.id === id),
    [visibleItems, id],
  );
  const canNavigateBetweenItems = currentIndex !== -1 && visibleItems.length > 1;

  const navigateWithItemTransition = React.useCallback(
    async (targetId: string, direction: ItemNavigationDirection) => {
      const [targetItem, targetPhoto] = await Promise.all([
        getItemById(targetId),
        getItemPhoto(targetId),
      ]);

      const nextPreloadedItemDetail = {
        id: targetId,
        item: targetItem,
        photo: targetPhoto?.photo ?? null,
      };
      const navigateToTargetItem = () => {
        setPreloadedItemDetail(nextPreloadedItemDetail);
        navigate(routes.inventoryItem(targetId));
      };

      document.documentElement.dataset.itemNavDirection = direction;

      if (typeof document.startViewTransition !== 'function') {
        setFallbackAnimationDirection(direction);
        navigateToTargetItem();
        return;
      }

      setFallbackAnimationDirection(null);
      document.startViewTransition(() => {
        flushSync(navigateToTargetItem);
      });
    },
    [navigate],
  );

  const goToPrevItem = React.useCallback(() => {
    if (!canNavigateBetweenItems) return;
    const prev = (currentIndex - 1 + visibleItems.length) % visibleItems.length;
    void navigateWithItemTransition(visibleItems[prev].id, 'prev');
  }, [canNavigateBetweenItems, currentIndex, visibleItems, navigateWithItemTransition]);

  const goToNextItem = React.useCallback(() => {
    if (!canNavigateBetweenItems) return;
    const next = (currentIndex + 1) % visibleItems.length;
    void navigateWithItemTransition(visibleItems[next].id, 'next');
  }, [canNavigateBetweenItems, currentIndex, visibleItems, navigateWithItemTransition]);

  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLElement &&
        e.target.closest(
          'input, textarea, select, [role="dialog"], [data-radix-popper-content-wrapper]',
        )
      )
        return;
      if (e.key === 'ArrowLeft') goToPrevItem();
      else if (e.key === 'ArrowRight') goToNextItem();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [goToPrevItem, goToNextItem]);

  const { dialogNode, showConfirm } = useAppDialog();

  const [openSection, setOpenSection] = React.useState<SectionId | null>(null);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  const currentPhoto = itemPhoto ?? '';

  React.useEffect(() => {
    if (!matchingPreloadedItemDetail || queriedItem === undefined || queriedItemPhoto === undefined)
      return;
    setPreloadedItemDetail(null);
  }, [matchingPreloadedItemDetail, queriedItem, queriedItemPhoto]);

  React.useEffect(() => {
    if (!item) return;
    const previousTitle = document.title;
    document.title = item.name;
    return () => {
      document.title = previousTitle;
    };
  }, [item]);

  const handleRetire = async () => {
    await retireItem(id || '');
  };

  const handleResurrect = async () => {
    await resurrectItem(id || '');
  };

  const handleDelete = async () => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This permanently removes the item and its photo.',
      variant: 'danger',
      confirmLabel: 'Delete',
    });
    if (!shouldDelete) return;
    await deleteItemWithPhoto(id || '');
    navigate(routes.inventory);
  };

  if (item === undefined || itemPhoto === undefined) {
    return (
      <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>
    );
  }
  if (item === null) {
    return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;
  }

  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.annualUsageFrequency,
  );

  return (
    <div data-test-id="item-detail-page">
      {canNavigateBetweenItems && (
        <>
          <button
            type="button"
            onClick={goToPrevItem}
            data-test-id="item-detail-prev-button"
            aria-label="Previous item"
            className="fixed left-3 top-1/2 z-30 flex h-12 w-12 -translate-y-1/2 items-center justify-center rounded-full border border-border bg-card text-foreground shadow-lg transition-colors hover:bg-accent md:left-6"
          >
            <ChevronLeftIcon className="h-5 w-5" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={goToNextItem}
            data-test-id="item-detail-next-button"
            aria-label="Next item"
            className="fixed right-3 top-1/2 z-30 flex h-12 w-12 -translate-y-1/2 items-center justify-center rounded-full border border-border bg-card text-foreground shadow-lg transition-colors hover:bg-accent md:right-6"
          >
            <ChevronRightIcon className="h-5 w-5" aria-hidden="true" />
          </button>
        </>
      )}

      <div
        className="item-detail-transition"
        data-fallback-nav-direction={fallbackAnimationDirection ?? undefined}
        onAnimationEnd={() => setFallbackAnimationDirection(null)}
      >
        {/* Basic + Physical */}
        <PageBlock>
          <div className="col-span-12 mt-8 md:col-span-3">
            <div className="relative mx-auto aspect-square w-full max-w-[220px] md:max-w-full">
              <Button
                type="button"
                data-test-id="item-detail-photo-button"
                aria-label={
                  itemPhoto ? `Open photo for ${item.name}` : `Add photo for ${item.name}`
                }
                onClick={() => setIsPhotoModalOpen(true)}
                variant="ghost"
                className="group relative h-full w-full overflow-hidden rounded-full p-0 shadow-2xl"
              >
                {itemPhoto ? (
                  <img
                    data-test-id="item-detail-photo"
                    src={itemPhoto}
                    alt={item.name}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                  />
                ) : (
                  <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-muted text-muted-foreground transition-colors group-hover:bg-muted/70">
                    <PhotoIcon className="h-12 w-12" aria-hidden="true" />
                    <span className="text-xs font-black uppercase tracking-[0.24em]">
                      Add photo
                    </span>
                  </div>
                )}
              </Button>
            </div>
          </div>

          <div className="col-span-12 flex flex-col gap-8 md:col-span-9">
            <ContentSection
              title="Basic"
              onEdit={() => setOpenSection('basic')}
              editTestId="item-detail-edit-basic-button"
              testId="item-detail-section-basic"
            >
              <div className="flex flex-col gap-4">
                <h1
                  data-test-id="item-detail-name"
                  title={item.name}
                  className="theme-heading min-w-0 line-clamp-2 text-3xl font-black leading-tight tracking-tight md:text-4xl"
                >
                  {item.name}
                </h1>
                {item.description && (
                  <p
                    data-test-id="item-detail-description"
                    title={item.description}
                    className="line-clamp-2 font-medium leading-relaxed text-slate-600 dark:text-slate-300"
                  >
                    {item.description}
                  </p>
                )}
                <div data-test-id="item-detail-tags" className="flex flex-wrap gap-2">
                  <ItemCategoryChip
                    category={item.category}
                    size="xl"
                    testId="item-detail-category"
                  />
                </div>
              </div>
            </ContentSection>

            <ContentSection
              title="Cost & Usage"
              onEdit={() => setOpenSection('cost')}
              editTestId="item-detail-edit-cost-button"
              testId="item-detail-section-cost"
            >
              <div className="flex flex-wrap gap-x-8 gap-y-5">
                <Field
                  label="Estimated Price"
                  value={
                    item.isPresent === true ? (
                      ITEM_DETAIL_PRESENT_PRICE_LABEL
                    ) : (
                      <MoneyAmount usd={item.purchasePrice || 0} rate={rate} />
                    )
                  }
                  testId="item-detail-price"
                  capitalize={false}
                />
                {annualUpkeep > 0 && (
                  <Field
                    label="Annual Upkeep"
                    value={<MoneyAmount usd={annualUpkeep} rate={rate} suffix="/yr" />}
                    testId="item-detail-annual-upkeep"
                    capitalize={false}
                  />
                )}
                <Field
                  label="Age"
                  value={formatItemAge(item.purchaseDate)}
                  testId="item-detail-purchase-date"
                />
                <Field
                  label="Usage Frequency"
                  value={getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}
                  testId="item-detail-annual-usage-frequency"
                />
              </div>
            </ContentSection>

            <ContentSection
              title="Physical"
              onEdit={() => setOpenSection('physical')}
              editTestId="item-detail-edit-physical-button"
              testId="item-detail-section-physical"
            >
              <div className="flex flex-wrap gap-3">
                <ItemDimensionsChip
                  volumeEstimate={item.volumeEstimate}
                  size="lg"
                  testId="item-detail-size"
                />
                <ItemWeightChip weight={item.weight} size="lg" testId="item-detail-weight" />
                <ItemMaterialChip
                  material={item.material}
                  size="lg"
                  testId="item-detail-material"
                />
                <ItemColorChip color={item.color} size="lg" testId="item-detail-color-name" />
              </div>
            </ContentSection>
          </div>
        </PageBlock>

        {/* Insights */}
        <PageBlock alt testId="item-detail-section-insights">
          <div className="hidden md:block md:col-span-3" />
          <ContentSection title="Insights" className="col-span-12 md:col-span-9">
            <div className="flex flex-wrap gap-x-8 gap-y-5">
              <Field
                label="Cost Per Use"
                value={<MoneyAmount usd={costPerUse} rate={rate} suffix="/use" />}
                testId="item-detail-cost-per-use"
                capitalize={false}
              />
            </div>
          </ContentSection>
        </PageBlock>

        {/* Dev */}
        {item.longDescription && (
          <PageBlock testId="item-detail-section-dev">
            <div className="hidden md:block md:col-span-3" />
            <ContentSection title="Dev" className="col-span-12 md:col-span-9">
              <p
                data-test-id="item-detail-long-description"
                className="font-medium leading-relaxed text-slate-600 dark:text-slate-300"
              >
                {item.longDescription}
              </p>
            </ContentSection>
          </PageBlock>
        )}

        {/* Actions */}
        <PageBlock testId="item-detail-section-actions">
          <div className="col-span-12 flex flex-wrap items-center justify-center gap-3">
            {item.isDead ? (
              <>
                <Button
                  type="button"
                  onClick={handleResurrect}
                  data-test-id="resurrect-item-button"
                  variant="default"
                >
                  ✦ Resurrect
                </Button>
                <Button
                  type="button"
                  onClick={handleDelete}
                  data-test-id="delete-item-button"
                  variant="destructive"
                >
                  Delete
                </Button>
              </>
            ) : (
              <Button
                type="button"
                onClick={handleRetire}
                data-test-id="retire-item-button"
                variant="destructive"
              >
                <Shovel className="h-4 w-4" aria-hidden="true" />
                Retire
              </Button>
            )}
          </div>
          <div className="col-span-12 mt-4 text-center text-[10px] font-black uppercase tracking-[0.18em] text-muted-foreground">
            Added{' '}
            <span data-test-id="item-detail-created" className="ml-1 normal-case tracking-normal">
              {new Date(item.creationTime).toLocaleDateString()}
            </span>
          </div>
        </PageBlock>
      </div>

      {/* Section edit dialogs */}
      <BasicSectionDialog
        open={openSection === 'basic'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />
      <CostUsageSectionDialog
        open={openSection === 'cost'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />
      <PhysicalSectionDialog
        open={openSection === 'physical'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={currentPhoto}
        itemName={item.name}
        onSave={async (photo, totalQuarterTurns) => {
          await saveItemWithPhoto(
            { ...item, orientation: rotateOrientation(item.orientation, totalQuarterTurns) },
            photo,
          );
        }}
      />

      {dialogNode}
    </div>
  );
};

export default ItemDetail;
