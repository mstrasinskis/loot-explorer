import React from 'react';
import { CheckIcon, PencilIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { PhotoIcon } from '@heroicons/react/24/outline';
import { RulerDimensionLine, TriangleAlertIcon } from 'lucide-react';
import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency';
import type { ItemVolumeEstimate } from '../../../itemVolumeEstimate';
import { hasVolumeDimensions } from '../../../itemVolumeEstimate';
import { useUserStore } from '../../../store';
import { formatItemAge } from '../../../utils/itemAgeUtils';
import { MoneyAmount } from '../../../components/MoneyIcon';
import ItemColorChip from '../../inventory/ItemColorChip';
import ItemMaterialChip from '../../inventory/ItemMaterialChip';
import ItemSizeChip from '../../inventory/ItemSizeChip';
import ItemCategoryChip from '../../inventory/ItemCategoryChip';
import ItemTagChip from '../../inventory/ItemTagChip';
import ItemWeightChip from '../../inventory/ItemWeightChip';
import ItemAvatar from '../../inventory/ItemAvatar';
import ItemEditDialog from '../../inventory/ItemEditDialog';
import PhotoEditDialog from '../../inventory/PhotoEditDialog';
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

const ContentSection: React.FC<{ title: string; children: React.ReactNode }> = ({
  title,
  children,
}) => (
  <div>
    <h4 className="theme-subtle-text mb-1.5 text-[9px] font-black uppercase tracking-widest">
      {title}
    </h4>
    {children}
  </div>
);

const Detail: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="flex flex-col gap-0.5">
    <span className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
      {label}
    </span>
    <span className="text-sm font-semibold">{children}</span>
  </div>
);

type NewItemCardProps = {
  item: PendingItem;
  index: number;
  similarItems: SimilarExistingItem[];
  onToggleIgnore: (id: string) => void;
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void;
};

const NewItemCard: React.FC<NewItemCardProps> = ({
  item,
  index,
  similarItems,
  onToggleIgnore,
  onUpdateItem,
}) => {
  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);
  const rate = useUserStore((s) => s.moneyConversionRate);

  const hasPhoto = item.croppedPhoto.trim() !== '';

  return (
    <>
      <Card id={`capture-card-${item.id}`} className="py-0 gap-0">
        <CardContent className="p-6">
          <div className="mb-4 flex justify-end gap-2">
            {!item.ignored && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-test-id={`capture-item-edit-button-${index + 1}`}
                onClick={() => setIsEditorOpen(true)}
              >
                <PencilIcon className="h-3.5 w-3.5" aria-hidden="true" />
                Edit
              </Button>
            )}
            <Button
              type="button"
              variant={item.ignored ? 'default' : 'secondary'}
              size="sm"
              data-test-id={`capture-item-ignore-toggle-${index + 1}`}
              onClick={() => onToggleIgnore(item.id)}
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
            </div>

            {/* Sections */}
            <div className="min-w-0 flex-1 flex flex-col gap-8">
              <ContentSection title="Basic">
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
              </ContentSection>

              {!item.ignored && (
                <>
                  <ContentSection title="Cost & Usage">
                    <div className="flex flex-wrap gap-x-6 gap-y-2">
                      <Detail label="Estimated Price">
                        <MoneyAmount usd={item.purchasePrice} rate={rate} />
                      </Detail>
                      {item.annualUpkeep > 0 && (
                        <Detail label="Annual Upkeep">
                          <MoneyAmount usd={item.annualUpkeep} rate={rate} suffix="/yr" />
                        </Detail>
                      )}
                      <Detail label="Age">{formatItemAge(item.purchaseDate)}</Detail>
                      <Detail label="Usage Frequency">
                        {getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}
                      </Detail>
                    </div>
                  </ContentSection>

                  <ContentSection title="Physical">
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
        onSave={async (photo) => {
          onUpdateItem(item.id, { croppedPhoto: photo });
        }}
      />
      <ItemEditDialog
        open={isEditorOpen}
        onClose={() => setIsEditorOpen(false)}
        item={item}
        onSave={async (fields) => {
          onUpdateItem(item.id, fields);
        }}
      />
    </>
  );
};

export default NewItemCard;
