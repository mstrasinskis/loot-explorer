import React from 'react';
import { Focus, ImageIcon, LoaderCircle, Pencil } from 'lucide-react';
import { DAYS_BETWEEN_USES_OPTIONS, normalizeDaysBetweenUses } from '../../../item/daysBetweenUses';
import { noteKey } from '../../../item/note';
import { formatItemQuantity } from '../../../item/itemQuantity';
import {
  OWNED_FOR_PRESET_DEFINITIONS,
  getOwnedForPresetForPurchaseDate,
  getPurchaseDateTimestampForOwnedForPreset,
} from '../../../item/itemPurchaseDate';
import { cn } from '../../../lib/utils';
import { formatUsd } from '../../../utils/moneyUtils';
import { rotateBox } from '../../../utils/imageUtils';
import { OptionSlider } from '../../../components/fields/OptionSlider';
import ItemEditDialog from '../../inventory/ItemEditDialog';
import PhotoEditDialog from '../../inventory/PhotoEditDialog';
import type { PendingItem } from './types';
import { NOTHING_FOUND_MESSAGE } from './useReviewBlur';
import { Button } from '../../../components/ui/button';
import { Switch } from '../../../components/ui/switch';

// The price slider's stops, in US dollars, finer where most things cost.
const PRICE_STEPS = [
  0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 120, 150, 180, 200, 250, 300, 350, 400,
  500, 600, 700, 800, 900, 1000,
];
const PRICE_STEP_LABELS = PRICE_STEPS.map(formatUsd);
const USE_LABELS = DAYS_BETWEEN_USES_OPTIONS.map((option) => option.shortLabel);
const OWNED_LABELS = OWNED_FOR_PRESET_DEFINITIONS.map((preset) => preset.buttonLabel);

// A price that recognition gave between two stops, or above the last, keeps the thumb at the
// nearest one until the slider moves.
const nearestPriceStep = (price: number): number =>
  PRICE_STEPS.reduce(
    (best, step, index) =>
      Math.abs(step - price) < Math.abs(PRICE_STEPS[best] - price) ? index : best,
    0,
  );

/** The blur of a row's photo, where the instance offers it. */
type PendingItemBlur = {
  /** Whether the row waits for its blur, or runs it. */
  isQueued: boolean;
  /** Whether the model found nothing on the row's photo as it is. */
  isNothingFound: boolean;
  onBlur: () => void;
  onRestore: () => void;
};

type PendingItemRowProps = {
  item: PendingItem;
  index: number;
  onToggleIgnore: (id: string) => void;
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void;
  blur?: PendingItemBlur;
};

/**
 * A recognized item as a row of the review: its photo, which opens the photo's editor, with its
 * quantity always in the photo's corner, which opens the item's editor, its name, notes and
 * functions, its editor and its keep switch, and under them its price, use and time owned as
 * sliders, disabled while the item is skipped. The time owned starts at *Brand New*, the date the
 * item gets unless the slider moves. A quantity above one stands out, so that a wrong count is seen before
 * the save. From `2xl` the row is a line of a table, whose header the review shows.
 *
 * Where the instance blurs, a kept row's photo carries the blur's badge in its other corner,
 * pressed once the photo is blurred, and a spinner in its place while the row waits for its blur
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md).
 */
const PendingItemRow: React.FC<PendingItemRowProps> = ({
  item,
  index,
  onToggleIgnore,
  onUpdateItem,
  blur,
}) => {
  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  const hasPhoto = item.croppedPhoto.trim() !== '';
  const isBlurred = item.photoBeforeBlur !== null;
  const isWaitingForBlur = !!blur?.isQueued && !item.ignored;
  const useIndex = Math.max(
    0,
    DAYS_BETWEEN_USES_OPTIONS.findIndex(
      (option) => option.value === normalizeDaysBetweenUses(item.daysBetweenUses),
    ),
  );
  // A date from the item's editor keeps the thumb at the nearest stop until the slider moves.
  const ownedPreset = getOwnedForPresetForPurchaseDate(item.purchaseDate);
  const ownedIndex = Math.max(
    0,
    OWNED_FOR_PRESET_DEFINITIONS.findIndex((preset) => preset.value === ownedPreset),
  );

  return (
    <li
      id={`capture-card-${item.id}`}
      className="flex flex-col gap-3 py-4 2xl:flex-row 2xl:items-center"
    >
      <div className="flex items-center gap-3 2xl:contents">
        <div className="relative flex shrink-0">
          <button
            type="button"
            onClick={() => setIsPhotoModalOpen(true)}
            aria-label={hasPhoto ? `Edit photo for ${item.name}` : 'Add photo'}
            className={cn(
              'group shrink-0 overflow-hidden rounded-2xl transition-opacity duration-150 2xl:rounded-lg',
              item.ignored && 'opacity-50',
            )}
          >
            {hasPhoto ? (
              <img
                src={item.croppedPhoto}
                alt=""
                className="size-16 object-cover transition duration-150 group-hover:brightness-95 2xl:size-12"
              />
            ) : (
              <span className="flex size-16 items-center justify-center bg-muted text-muted-foreground transition-colors duration-150 group-hover:bg-accent 2xl:size-12">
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
          {isWaitingForBlur && (
            <span
              aria-hidden="true"
              data-test-id={`capture-item-blur-waiting-${index + 1}`}
              className="pointer-events-none absolute inset-0 flex items-center justify-center"
            >
              <span className="flex size-7 items-center justify-center rounded-full bg-background">
                <LoaderCircle className="size-4 motion-safe:animate-spin motion-reduce:animate-pulse" />
              </span>
            </span>
          )}
          {blur && hasPhoto && !item.ignored && !blur.isQueued && (
            <button
              type="button"
              onClick={isBlurred ? blur.onRestore : blur.onBlur}
              aria-label={
                isBlurred
                  ? `Restore original photo of ${item.name}`
                  : `Blur background of ${item.name}`
              }
              title={isBlurred ? 'Restore original' : 'Blur background'}
              data-test-id={`capture-item-blur-button-${index + 1}`}
              className={cn(
                'absolute -top-1.5 -right-1.5 flex size-6 items-center justify-center rounded-full border-2 border-background transition duration-150 after:absolute after:-inset-2.5',
                isBlurred
                  ? 'bg-primary text-primary-foreground hover:brightness-95'
                  : 'bg-muted text-foreground hover:bg-accent',
              )}
            >
              <Focus aria-hidden="true" className="size-3.5" />
            </button>
          )}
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
          {blur?.isNothingFound && !item.ignored && (
            <p
              role="status"
              data-test-id={`capture-item-blur-error-${index + 1}`}
              className="text-sm text-destructive"
            >
              {NOTHING_FOUND_MESSAGE}
            </p>
          )}
        </div>
        {/* As wide with the editor's button as without it, so that the table's columns stay. */}
        <div className="flex shrink-0 items-center justify-end 2xl:order-last 2xl:w-22">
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
      <div className="grid grid-cols-2 gap-x-6 lg:max-w-md lg:pl-19 2xl:contents">
        <OptionSlider
          options={PRICE_STEP_LABELS}
          index={nearestPriceStep(item.purchasePrice)}
          onChange={(next) => onUpdateItem(item.id, { purchasePrice: PRICE_STEPS[next] ?? 0 })}
          label={formatUsd(item.purchasePrice)}
          name={item.quantity > 1 ? 'Price each' : 'Price'}
          nameClassName="2xl:hidden"
          ariaLabel={item.quantity > 1 ? `Price of one ${item.name}` : `Price of ${item.name}`}
          disabled={item.ignored}
          className="2xl:w-24 2xl:shrink-0"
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
          nameClassName="2xl:hidden"
          ariaLabel={`How often you use ${item.name}`}
          disabled={item.ignored}
          className="2xl:w-32 2xl:shrink-0"
          testIdPrefix={`capture-item-use-${index + 1}`}
        />
        <OptionSlider
          options={OWNED_LABELS}
          index={ownedIndex}
          onChange={(next) =>
            onUpdateItem(item.id, {
              purchaseDate: getPurchaseDateTimestampForOwnedForPreset(
                OWNED_FOR_PRESET_DEFINITIONS[next]?.value ?? ownedPreset,
              ),
            })
          }
          label={OWNED_FOR_PRESET_DEFINITIONS[ownedIndex]?.friendlyLabel ?? 'Brand New'}
          name="Owned"
          nameClassName="2xl:hidden"
          ariaLabel={`How long you have had ${item.name}`}
          disabled={item.ignored}
          className="col-span-2 2xl:w-36 2xl:shrink-0"
          testIdPrefix={`capture-item-owned-${index + 1}`}
        />
      </div>

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={item.croppedPhoto}
        itemName={item.name}
        // A rotation turns the item's box with the photo, a new photo has none, and either drops
        // the blur.
        onSave={async (photo, quarterTurns) => {
          onUpdateItem(item.id, {
            croppedPhoto: photo,
            photoBeforeBlur: null,
            photoBox:
              quarterTurns === null || item.photoBox === null
                ? null
                : rotateBox(item.photoBox, quarterTurns),
          });
        }}
        backgroundBlur={
          blur && !item.ignored
            ? {
                isBlurred,
                original: item.photoBeforeBlur,
                status: blur.isQueued ? 'blurring' : null,
                error: blur.isNothingFound ? NOTHING_FOUND_MESSAGE : null,
                onBlur: blur.onBlur,
                onRestore: blur.onRestore,
              }
            : undefined
        }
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
