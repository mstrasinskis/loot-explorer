import React from 'react';
import { CheckIcon, PencilIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { PhotoIcon } from '@heroicons/react/24/outline';
import { RulerDimensionLine, TriangleAlertIcon } from 'lucide-react';
import type { Item } from '../../../itemTypes';
import type { ItemVolumeEstimate } from '../../../itemVolumeEstimate';
import ItemColorChip from '../../inventory/ItemColorChip';
import ItemMaterialChip from '../../inventory/ItemMaterialChip';
import ItemSizeChip from '../../inventory/ItemSizeChip';
import ItemCategoryChip from '../../inventory/ItemCategoryChip';
import ItemTagChip from '../../inventory/ItemTagChip';
import ItemWeightChip from '../../inventory/ItemWeightChip';
import PresentBadge from '../../inventory/PresentBadge';
import ItemAvatar from '../../inventory/ItemAvatar';
import BasicSectionDialog from '../../inventory/sections/BasicSectionDialog';
import PhysicalSectionDialog from '../../inventory/sections/PhysicalSectionDialog';
import PhotoEditDialog from '../../inventory/PhotoEditDialog';
import { rotateOrientation } from '../../../itemOrientation';
import { hasVolumeDimensions } from '../../../itemVolumeEstimate';
import BasicSectionFormFields, {
  buildBasicDraft,
  basicDraftToUpdates,
  type BasicDraft,
} from '../../inventory/sections/BasicSectionFormFields';
import PhysicalSectionFormFields, {
  buildPhysicalDraft,
  physicalDraftToUpdates,
  type PhysicalDraft,
} from '../../inventory/sections/PhysicalSectionFormFields';
import CostUsageSectionFormFields, {
  buildCostUsageDraft,
  costUsageDraftToUpdates,
} from '../../inventory/sections/CostUsageSectionFormFields';
import type { PendingItem, SimilarExistingItem } from './types';
import { Alert, AlertDescription, AlertTitle } from '../../../components/ui/alert';
import { AvatarGroup } from '../../../components/ui/avatar';
import { Badge } from '../../../components/ui/badge';
import { Button } from '../../../components/ui/button';
import { Card, CardContent } from '../../../components/ui/card';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '../../../components/ui/tooltip';

const fmtNum = (n: number): string =>
  n % 1 === 0 ? n.toString() : parseFloat(n.toFixed(1)).toString();

const VolumeEstimateDisplay: React.FC<{ estimate: ItemVolumeEstimate }> = ({ estimate }) => {
  const { dimensionsCm: d, compressibility } = estimate;

  return (
    <div className="mt-2">
      <div className="flex flex-wrap gap-1">
        <Badge variant="outline" className="gap-1 px-2 py-1 text-[10px] font-semibold">
          <RulerDimensionLine className="h-3 w-3 shrink-0" aria-hidden="true" />
          {fmtNum(d.width)} × {fmtNum(d.height)} × {fmtNum(d.depth)} cm
        </Badge>
        {compressibility !== 'none' && (
          <Badge variant="secondary" className="px-2 py-1 text-[10px] font-semibold">
            {compressibility} compression
          </Badge>
        )}
      </div>
    </div>
  );
};

type SectionId = 'basic' | 'physical';

const pendingToItem = (pending: PendingItem): Item => ({
  id: pending.id,
  creationTime: 0,
  lastEditedTime: 0,
  name: pending.name,
  description: pending.description,
  size: pending.size,
  tags: pending.tags,
  color: pending.color,
  material: pending.material,
  purchaseDate: pending.purchaseDate,
  purchaseDateInput: pending.purchaseDateInput,
  purchasePrice: pending.purchasePrice || 0,
  annualUpkeep: pending.annualUpkeep,
  annualUsageFrequency: pending.annualUsageFrequency,
  storedIn: pending.storedIn,
  isContainer: pending.isContainer,
  isPresent: pending.isPresent,
  category: pending.category,
  weight: pending.weight,
  volumeEstimate: pending.volumeEstimate,
  orientation: pending.orientation,
  usageFrequencyInput: pending.usageFrequencyInput,

  detected: pending.detected,
});

const ContentSection: React.FC<{
  title: string;
  onEdit?: () => void;
  children: React.ReactNode;
}> = ({ title, onEdit, children }) => (
  <div>
    <div className="mb-1.5 flex items-center justify-between">
      <h4 className="theme-subtle-text text-[9px] font-black uppercase tracking-widest">{title}</h4>
      {onEdit && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onEdit}
          className="h-6 gap-1 px-2 text-xs"
        >
          <PencilIcon className="h-3 w-3" aria-hidden="true" />
          <span>Edit</span>
        </Button>
      )}
    </div>
    {children}
  </div>
);

type NewItemCardProps = {
  item: PendingItem;
  index: number;
  similarItems: SimilarExistingItem[];
  inlineSections?: ReadonlyArray<'basic' | 'cost' | 'physical'>;
  showIgnoreButton?: boolean;
  onToggleIgnore?: (id: string) => void;
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void;
};

const NewItemCard: React.FC<NewItemCardProps> = ({
  item,
  index,
  similarItems,
  inlineSections = [],
  showIgnoreButton = true,
  onToggleIgnore,
  onUpdateItem,
}) => {
  const [openSection, setOpenSection] = React.useState<SectionId | null>(null);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);
  const [costDraft, setCostDraft] = React.useState(() => buildCostUsageDraft(pendingToItem(item)));
  const [basicDraft, setBasicDraft] = React.useState<BasicDraft>(() =>
    buildBasicDraft(pendingToItem(item)),
  );
  const [physicalDraft, setPhysicalDraft] = React.useState<PhysicalDraft>(() =>
    buildPhysicalDraft(pendingToItem(item)),
  );

  const handleCostChange = (draft: ReturnType<typeof buildCostUsageDraft>) => {
    setCostDraft(draft);
    onUpdateItem(item.id, costUsageDraftToUpdates(draft));
  };

  const handleBasicChange = (draft: BasicDraft) => {
    setBasicDraft(draft);
    onUpdateItem(item.id, basicDraftToUpdates(draft));
  };

  const handlePhysicalChange = (draft: PhysicalDraft) => {
    setPhysicalDraft(draft);
    onUpdateItem(item.id, physicalDraftToUpdates(draft));
  };

  const isBasicInline = inlineSections.includes('basic');
  const isPhysicalInline = inlineSections.includes('physical');
  const hasPhoto = item.croppedPhoto.trim() !== '';

  return (
    <>
      <Card id={`capture-card-${item.id}`} className="py-0 gap-0">
        <CardContent className="p-6">
          {showIgnoreButton && (
            <div className="mb-4 flex justify-end">
              <Button
                type="button"
                variant={item.ignored ? 'default' : 'secondary'}
                size="sm"
                data-test-id={`capture-item-ignore-toggle-${index + 1}`}
                onClick={() => onToggleIgnore?.(item.id)}
              >
                {item.ignored ? (
                  <>
                    <CheckIcon className="h-3.5 w-3.5" />
                    Keep
                  </>
                ) : (
                  <>
                    <XMarkIcon className="h-3.5 w-3.5" />
                    Ignore
                  </>
                )}
              </Button>
            </div>
          )}

          {similarItems.length > 0 && !item.ignored && (
            <Alert
              data-test-id={`capture-item-similar-list-${index + 1}`}
              className="mb-6 border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-50"
            >
              <TriangleAlertIcon className="h-4 w-4 !text-amber-600 dark:!text-amber-400" />
              <AlertTitle>Similar Items Detected</AlertTitle>
              <AlertDescription>
                <TooltipProvider>
                  <AvatarGroup className="mt-1">
                    {similarItems.map((similarItem, similarIndex) => (
                      <Tooltip key={similarItem.item.id}>
                        <TooltipTrigger asChild>
                          <span
                            data-test-id={`capture-item-similar-row-${index + 1}-${similarIndex + 1}`}
                          >
                            <ItemAvatar
                              item={similarItem.item}
                              photo={similarItem.photo ?? undefined}
                              size="xl"
                            />
                          </span>
                        </TooltipTrigger>
                        <TooltipContent>
                          <span
                            data-test-id={`capture-item-similar-name-${index + 1}-${similarIndex + 1}`}
                          >
                            {similarItem.item.name}
                          </span>
                        </TooltipContent>
                      </Tooltip>
                    ))}
                  </AvatarGroup>
                </TooltipProvider>
              </AlertDescription>
            </Alert>
          )}

          <div
            className={`flex flex-col items-center gap-4 md:gap-6 sm:flex-row sm:items-start transition-all duration-300 ${item.ignored ? 'opacity-40 grayscale' : ''}`}
          >
            {/* Photo */}
            <div className="relative shrink-0">
              <button
                type="button"
                onClick={() => setIsPhotoModalOpen(true)}
                aria-label={hasPhoto ? `Edit photo for ${item.name}` : 'Add photo'}
                className={`group relative flex items-center justify-center size-[100px] md:size-[120px] md:mt-3 overflow-hidden rounded-full shadow-2xl focus:outline-none ${!hasPhoto ? 'border-2 border-dashed border-border bg-muted' : ''}`}
              >
                {hasPhoto ? (
                  <img
                    src={item.croppedPhoto}
                    alt={item.name}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                  />
                ) : (
                  <div className="flex flex-col items-center justify-center gap-1 text-muted-foreground">
                    <PhotoIcon className="h-7 w-7" aria-hidden="true" />
                    <span className="text-[10px] font-medium">Add photo</span>
                  </div>
                )}
              </button>
              {item.isPresent && (
                <PresentBadge
                  testId={`capture-item-present-badge-${index + 1}`}
                  className="left-1 top-1"
                />
              )}
            </div>

            {/* Sections */}
            <div className="min-w-0 flex-1 flex flex-col gap-8">
              {/* Basic */}
              <ContentSection
                title="Basic"
                onEdit={!item.ignored && !isBasicInline ? () => setOpenSection('basic') : undefined}
              >
                {isBasicInline ? (
                  <div className="rounded-2xl border border-border bg-muted/40 shadow p-3">
                    <BasicSectionFormFields
                      draft={basicDraft}
                      onChange={handleBasicChange}
                      className="space-y-3"
                    />
                  </div>
                ) : (
                  <div className="flex flex-col gap-1.5">
                    <h3
                      className={`theme-heading font-black text-xl leading-tight tracking-tight ${item.ignored ? 'line-through' : ''}`}
                    >
                      {item.name}
                    </h3>
                    {item.description && (
                      <p
                        className={`line-clamp-2 text-xs leading-snug text-slate-600 dark:text-slate-300 ${item.ignored ? 'line-through' : ''}`}
                      >
                        {item.description}
                      </p>
                    )}
                    <div className="flex flex-wrap gap-1">
                      <ItemCategoryChip category={item.category} />
                      {item.tags.map((tag) => (
                        <ItemTagChip key={tag} tag={tag} />
                      ))}
                    </div>
                  </div>
                )}
              </ContentSection>

              {!item.ignored && (
                <>
                  {/* Cost & Usage — inline form */}
                  <ContentSection title="Cost & Usage">
                    <div className="rounded-2xl border border-border bg-muted/40 shadow p-3">
                      <CostUsageSectionFormFields
                        draft={costDraft}
                        onChange={handleCostChange}
                        className="space-y-3"
                      />
                    </div>
                  </ContentSection>

                  {/* Physical */}
                  <ContentSection
                    title="Physical"
                    onEdit={!isPhysicalInline ? () => setOpenSection('physical') : undefined}
                  >
                    {isPhysicalInline ? (
                      <div className="rounded-2xl border border-border bg-muted/40 shadow p-3">
                        <PhysicalSectionFormFields
                          draft={physicalDraft}
                          onChange={handlePhysicalChange}
                          className="space-y-3"
                        />
                      </div>
                    ) : (
                      <div className="flex flex-col gap-2">
                        <div className="flex flex-wrap gap-2">
                          <ItemSizeChip itemSize={item.size} />
                          <ItemWeightChip weight={item.weight} />
                          <ItemMaterialChip material={item.material} />
                          <ItemColorChip color={item.color} />
                        </div>
                        {hasVolumeDimensions(item.volumeEstimate) && (
                          <VolumeEstimateDisplay estimate={item.volumeEstimate} />
                        )}
                      </div>
                    )}
                  </ContentSection>
                </>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={item.croppedPhoto}
        itemName={item.name}
        onSave={async (photo, totalQuarterTurns) => {
          onUpdateItem(item.id, {
            croppedPhoto: photo,
            orientation: rotateOrientation(item.orientation, totalQuarterTurns),
          });
        }}
      />
      {!isBasicInline && (
        <BasicSectionDialog
          open={openSection === 'basic'}
          onClose={() => setOpenSection(null)}
          item={pendingToItem(item)}
          photo={item.croppedPhoto}
          onSave={async (updatedItem) => {
            onUpdateItem(item.id, {
              name: updatedItem.name,
              description: updatedItem.description,
              category: updatedItem.category,
              tags: updatedItem.tags,
            });
          }}
        />
      )}
      {!isPhysicalInline && (
        <PhysicalSectionDialog
          open={openSection === 'physical'}
          onClose={() => setOpenSection(null)}
          item={pendingToItem(item)}
          photo={item.croppedPhoto}
          onSave={async (updatedItem) => {
            onUpdateItem(item.id, {
              size: updatedItem.size,
              weight: updatedItem.weight,
              color: updatedItem.color,
              material: updatedItem.material,
              volumeEstimate: updatedItem.volumeEstimate,
            });
          }}
        />
      )}
    </>
  );
};

export default NewItemCard;
