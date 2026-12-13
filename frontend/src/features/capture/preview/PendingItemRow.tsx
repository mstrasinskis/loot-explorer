import React from 'react';
import { ImageIcon, Pencil } from 'lucide-react';
import { DAYS_BETWEEN_USES_OPTIONS, normalizeDaysBetweenUses } from '../../../item/daysBetweenUses';
import { noteKey } from '../../../item/note';
import { formatItemQuantity } from '../../../item/itemQuantity';
import { cn } from '../../../lib/utils';
import { formatUsd } from '../../../utils/moneyUtils';
import { OptionSlider } from '../../../components/fields/OptionSlider';
import ItemEditDialog from '../../inventory/ItemEditDialog';
import PhotoEditDialog from '../../inventory/PhotoEditDialog';
import type { PendingItem } from './types';
import { Button } from '../../../components/ui/button';
import { Switch } from '../../../components/ui/switch';

// The price slider's stops, in US dollars, finer where most things cost.
const PRICE_STEPS = [
  0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 120, 150, 180, 200, 250, 300, 350, 400,
  500, 600, 700, 800, 900, 1000,
];
const PRICE_STEP_LABELS = PRICE_STEPS.map(formatUsd);
const USE_LABELS = DAYS_BETWEEN_USES_OPTIONS.map((option) => option.shortLabel);

// A price that recognition gave between two stops, or above the last, keeps the thumb at the
// nearest one until the slider moves.
const nearestPriceStep = (price: number): number =>
  PRICE_STEPS.reduce(
    (best, step, index) =>
      Math.abs(step - price) < Math.abs(PRICE_STEPS[best] - price) ? index : best,
    0,
  );

type PendingItemRowProps = {
  item: PendingItem;
  index: number;
  onToggleIgnore: (id: string) => void;
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void;
};

/**
 * A recognized item as a row of the review: its photo, which opens the photo's editor, with its
 * quantity always in the photo's corner, which opens the item's editor, its name, notes and
 * functions, its editor and its keep switch, and under them its price and use as sliders, disabled
 * while the item is skipped. A quantity above one stands out, so that a wrong count is seen before
 * the save. From `xl` the row is a line of a table, whose header the review shows.
 */
const PendingItemRow: React.FC<PendingItemRowProps> = ({
  item,
  index,
  onToggleIgnore,
  onUpdateItem,
}) => {
  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  const hasPhoto = item.croppedPhoto.trim() !== '';
  const useIndex = Math.max(
    0,
    DAYS_BETWEEN_USES_OPTIONS.findIndex(
      (option) => option.value === normalizeDaysBetweenUses(item.daysBetweenUses),
    ),
  );

  return (
    <li
      id={`capture-card-${item.id}`}
      className="flex flex-col gap-3 py-4 xl:flex-row xl:items-center"
    >
      <div className="flex items-center gap-3 xl:contents">
        <div className="relative flex shrink-0">
          <button
            type="button"
            onClick={() => setIsPhotoModalOpen(true)}
            aria-label={hasPhoto ? `Edit photo for ${item.name}` : 'Add photo'}
            className={cn(
              'group shrink-0 overflow-hidden rounded-2xl transition-opacity duration-150 xl:rounded-lg',
              item.ignored && 'opacity-50',
            )}
          >
            {hasPhoto ? (
              <img
                src={item.croppedPhoto}
                alt=""
                className="size-16 object-cover transition duration-150 group-hover:brightness-95 xl:size-12"
              />
            ) : (
              <span className="flex size-16 items-center justify-center bg-muted text-muted-foreground transition-colors duration-150 group-hover:bg-accent xl:size-12">
                <ImageIcon aria-hidden="true" />
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setIsEditorOpen(true)}
            disabled={item.ignored}
            aria-label={`Quantity of ${item.name}: ${item.quantity}`}
            data-test-id={`capture-item-quantity-${index + 1}`}
            className={cn(
              'absolute -right-1.5 -bottom-1.5 flex h-6 min-w-6 items-center justify-center rounded-full border-2 border-background px-1.5 text-sm font-medium tabular-nums transition duration-150 disabled:opacity-50',
              item.quantity > 1
                ? 'bg-primary text-primary-foreground hover:brightness-95'
                : 'bg-muted text-foreground hover:bg-accent',
            )}
          >
            {formatItemQuantity(item.quantity)}
          </button>
        </div>
        <div className="min-w-0 flex-1">
          <h3 className={cn('wrap-anywhere', item.ignored && 'text-muted-foreground')}>
            {item.name}
          </h3>
          {item.notes.length > 0 && (
            <ul
              data-test-id={`capture-item-notes-${index + 1}`}
              className="line-clamp-2 text-sm text-muted-foreground"
            >
              {item.notes.map((note, noteIndex) => (
                <React.Fragment key={noteKey(note)}>
                  {noteIndex > 0 && ' '}
                  <li className="inline">{note.text}</li>
                </React.Fragment>
              ))}
            </ul>
          )}
          {item.functions.length > 0 && (
            <p
              data-test-id={`capture-item-functions-${index + 1}`}
              className="line-clamp-1 text-sm text-muted-foreground"
            >
              {item.functions.map((fn) => fn.text).join(' · ')}
            </p>
          )}
        </div>
        {/* As wide with the editor's button as without it, so that the table's columns stay. */}
        <div className="flex shrink-0 items-center justify-end xl:order-last xl:w-22">
          {!item.ignored && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Edit ${item.name}`}
              data-test-id={`capture-item-edit-button-${index + 1}`}
              onClick={() => setIsEditorOpen(true)}
            >
              <Pencil aria-hidden="true" />
            </Button>
          )}
          <Switch
            checked={!item.ignored}
            onCheckedChange={() => onToggleIgnore(item.id)}
            aria-label={`Keep ${item.name}`}
            data-test-id={`capture-item-ignore-toggle-${index + 1}`}
            className="mx-1"
          />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-x-6 lg:max-w-md lg:pl-19 xl:contents">
        <OptionSlider
          options={PRICE_STEP_LABELS}
          index={nearestPriceStep(item.purchasePrice)}
          onChange={(next) => onUpdateItem(item.id, { purchasePrice: PRICE_STEPS[next] ?? 0 })}
          label={formatUsd(item.purchasePrice)}
          name={item.quantity > 1 ? 'Price each' : 'Price'}
          nameClassName="xl:hidden"
          ariaLabel={item.quantity > 1 ? `Price of one ${item.name}` : `Price of ${item.name}`}
          disabled={item.ignored}
          className="xl:w-24 xl:shrink-0"
          testIdPrefix={`capture-item-price-${index + 1}`}
        />
        <OptionSlider
          options={USE_LABELS}
          index={useIndex}
          onChange={(next) =>
            onUpdateItem(item.id, {
              daysBetweenUses: DAYS_BETWEEN_USES_OPTIONS[next]?.value ?? 0,
            })
          }
          label={USE_LABELS[useIndex] ?? 'Never'}
          name="Use"
          nameClassName="xl:hidden"
          ariaLabel={`How often you use ${item.name}`}
          disabled={item.ignored}
          className="xl:w-32 xl:shrink-0"
          testIdPrefix={`capture-item-use-${index + 1}`}
        />
      </div>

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
    </li>
  );
};

export default PendingItemRow;
