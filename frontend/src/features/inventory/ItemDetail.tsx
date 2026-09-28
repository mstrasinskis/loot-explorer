import React from 'react';
import { PencilIcon, PhotoIcon, TrashIcon } from '@heroicons/react/24/outline';
import { getDaysBetweenUsesLabel } from '../../daysBetweenUses';
import { calculateCostPerUse } from '../../utils/itemCostUtils';
import { formatItemAge } from '../../utils/itemAgeUtils';
import ItemCategoryChip from './ItemCategoryChip';
import ItemColorChip from './ItemColorChip';
import ItemMaterialChip from './ItemMaterialChip';
import ItemDimensionsChip from './ItemDimensionsChip';
import ItemWeightChip from './ItemWeightChip';
import {
  useDeleteItemWithPhoto,
  useItemById,
  useItemPhoto,
  useSaveItemWithPhoto,
} from '../../itemQueries';
import { useAppDialog } from '../../hooks/useAppDialog';
import { MoneyAmount } from '../../components/MoneyIcon';
import { useUserStore } from '../../store';
import { Button } from '../../components/ui/button';
import LoadError from '../../components/app/LoadError';
import ItemEditDialog from './ItemEditDialog';
import PhotoEditDialog from './PhotoEditDialog';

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
  testId?: string;
  className?: string;
  children: React.ReactNode;
}> = ({ title, testId, className, children }) => (
  <div data-test-id={testId} className={className}>
    <h2 className="theme-subtle-text mb-3 text-xs font-black uppercase tracking-widest">{title}</h2>
    {children}
  </div>
);

const Field: React.FC<{
  label: React.ReactNode;
  value: React.ReactNode;
  testId: string;
  capitalize?: boolean;
}> = ({ label, value, testId, capitalize = true }) => (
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

type ItemDetailProps = {
  itemId: string;
  /** Called once the item is deleted. */
  onDeleted: () => void;
};

/** An item's photo, fields and actions. */
const ItemDetail: React.FC<ItemDetailProps> = ({ itemId, onDeleted }) => {
  const itemQuery = useItemById(itemId);
  const photoQuery = useItemPhoto(itemId);
  const item = itemQuery.data;
  const itemPhoto = photoQuery.data;
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const { mutateAsync: deleteItem } = useDeleteItemWithPhoto();
  const rate = useUserStore((s) => s.moneyConversionRate);

  const { dialogNode, showAlert, showConfirm } = useAppDialog();

  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  const currentPhoto = itemPhoto ?? '';

  React.useEffect(() => {
    if (!item) return;
    const previousTitle = document.title;
    document.title = item.name;
    return () => {
      document.title = previousTitle;
    };
  }, [item]);

  const handleDelete = async () => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This permanently removes the item and its photo.',
      variant: 'danger',
      confirmLabel: 'Delete',
    });
    if (!shouldDelete) return;
    try {
      await deleteItem(itemId);
    } catch (error) {
      console.error('Delete error:', error);
      void showAlert({
        title: 'Delete failed',
        message: 'The item could not be deleted. Please try again.',
        variant: 'danger',
      });
      return;
    }
    onDeleted();
  };

  if (item === null) {
    return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;
  }
  if (item === undefined || itemPhoto === undefined) {
    const loadQueries = [itemQuery, photoQuery];
    const failedQuery = loadQueries.find((query) => query.isError && !query.isFetching);
    if (failedQuery) {
      return (
        <div className="mx-auto max-w-6xl px-4 pt-6 md:px-8">
          <LoadError
            error={failedQuery.error}
            message="Couldn't load the item."
            onRetry={() => {
              for (const query of loadQueries) {
                if (query.isError) void query.refetch();
              }
            }}
            testId="item-detail-load-error"
          />
        </div>
      );
    }
    return (
      <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>
    );
  }

  const annualUpkeep = item.annualUpkeep;
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.daysBetweenUses,
  );

  return (
    <div data-test-id="item-detail-page">
      {/* Basic + Physical */}
      <PageBlock>
        <div className="col-span-12 mt-8 md:col-span-3">
          <div className="relative mx-auto aspect-square w-full max-w-[220px] md:max-w-full">
            <Button
              type="button"
              data-test-id="item-detail-photo-button"
              aria-label={itemPhoto ? `Open photo for ${item.name}` : `Add photo for ${item.name}`}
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
                  <span className="text-xs font-black uppercase tracking-[0.24em]">Add photo</span>
                </div>
              )}
            </Button>
          </div>
        </div>

        <div className="col-span-12 flex flex-col gap-8 md:col-span-9">
          <ContentSection title="Basic" testId="item-detail-section-basic">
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
                  className="font-medium leading-relaxed text-slate-600 dark:text-slate-300"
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

          <ContentSection title="Cost & Usage" testId="item-detail-section-cost">
            <div className="flex flex-wrap gap-x-8 gap-y-5">
              <Field
                label="Estimated Price"
                value={<MoneyAmount usd={item.purchasePrice || 0} rate={rate} />}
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
                value={getDaysBetweenUsesLabel(item.daysBetweenUses)}
                testId="item-detail-days-between-uses"
              />
            </div>
          </ContentSection>

          <ContentSection title="Physical" testId="item-detail-section-physical">
            <div className="flex flex-wrap gap-3">
              <ItemDimensionsChip
                dimensions={item.dimensionsCm}
                size="lg"
                testId="item-detail-dimensions"
              />
              <ItemWeightChip weight={item.weight} size="lg" testId="item-detail-weight" />
              <ItemMaterialChip material={item.material} size="lg" testId="item-detail-material" />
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
              value={
                costPerUse === null ? (
                  '—'
                ) : (
                  <MoneyAmount usd={costPerUse} rate={rate} suffix="/use" />
                )
              }
              testId="item-detail-cost-per-use"
              capitalize={false}
            />
          </div>
        </ContentSection>
      </PageBlock>

      {/* Actions */}
      <PageBlock testId="item-detail-section-actions">
        <div className="col-span-12 flex flex-wrap items-center justify-center gap-3">
          <Button
            type="button"
            variant="outline"
            data-test-id="item-detail-edit-button"
            onClick={() => setIsEditorOpen(true)}
          >
            <PencilIcon className="h-4 w-4" aria-hidden="true" />
            <span>Edit</span>
          </Button>
          <Button
            type="button"
            onClick={handleDelete}
            data-test-id="delete-item-button"
            variant="destructive"
          >
            <TrashIcon className="h-4 w-4" aria-hidden="true" />
            <span>Delete</span>
          </Button>
        </div>
        <div className="col-span-12 mt-4 text-center text-[10px] font-black uppercase tracking-[0.18em] text-muted-foreground">
          Added{' '}
          <span data-test-id="item-detail-created" className="ml-1 normal-case tracking-normal">
            {new Date(item.creationTime).toLocaleDateString()}
          </span>
        </div>
      </PageBlock>

      <ItemEditDialog
        open={isEditorOpen}
        onClose={() => setIsEditorOpen(false)}
        item={item}
        onSave={(fields) => saveItem({ item: { ...item, ...fields }, photo: currentPhoto })}
      />

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={currentPhoto}
        itemName={item.name}
        onSave={async (photo) => {
          await saveItem({ item, photo });
        }}
      />

      {dialogNode}
    </div>
  );
};

export default ItemDetail;
