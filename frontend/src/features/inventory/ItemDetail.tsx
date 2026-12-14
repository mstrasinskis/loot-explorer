import React from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router-dom';
import { ImageIcon, Pencil, Trash2 } from 'lucide-react';
import { getDaysBetweenUsesLabel } from '../../item/daysBetweenUses';
import { ITEM_CATEGORY_LABELS } from '../../item/itemCategory';
import { getItemColorSwatchStyle, toColorTestIdPart } from '../../item/itemColor';
import { noteKey } from '../../item/note';
import { calculateCostPerUse } from '../../utils/itemCostUtils';
import { formatItemAge } from '../../utils/itemAgeUtils';
import { itemPictureUrl } from '../../item/itemApi';
import {
  useAllItems,
  useDeleteItem,
  useItemById,
  useOriginalPhoto,
  useSaveItemWithPhoto,
} from '../../item/itemQueries';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useIsDesktop } from '../../hooks/useIsDesktop';
import { askAboutState, routes } from '../../routes';
import { useDocumentTitle } from '../../hooks/useDocumentTitle';
import { MoneyAmount } from '../../components/MoneyAmount';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import LoadError from '../../components/app/LoadError';
import { cn } from '../../lib/utils';
import { useBackgroundBlurOffered } from '../settings/versionApi';
import BackgroundBlurButton from './BackgroundBlurButton';
import ItemEditDialog from './ItemEditDialog';
import ItemMarkButtons from './ItemMarkButtons';
import PhotoEditDialog from './PhotoEditDialog';
import { useItemPhotoBlur } from './useItemPhotoBlur';

/** A figure of the grid: its value as a Heading, and its label under it. */
const GridFigure: React.FC<{ label: string; testId: string; children: React.ReactNode }> = ({
  label,
  testId,
  children,
}) => (
  <div className="flex flex-col-reverse">
    <dt className="text-sm text-muted-foreground">{label}</dt>
    <dd data-test-id={testId} className="font-heading text-xl font-medium tabular-nums">
      {children}
    </dd>
  </div>
);

const sentenceCase = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

type ItemDetailProps = {
  itemId: string;
  /** Called once the item is deleted. */
  onDeleted: () => void;
};

/**
 * An item's photo, its name with the line of its category, colours and container, its marks, its
 * cost per use and its other figures, its functions as chips, its notes, and at the foot its actions, which
 * stay in view. The card shows once the item has loaded, and the photo, larger, comes after it in
 * its place, which a failed photo fills with its retry: the edit and the delete never wait for it.
 */
const ItemDetail: React.FC<ItemDetailProps> = ({ itemId, onDeleted }) => {
  const itemQuery = useItemById(itemId);
  const item = itemQuery.data;
  // The catalog, for the name of the container, which the chat under the item has loaded.
  const { data: catalog } = useAllItems();
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const { mutateAsync: deleteItem } = useDeleteItem();
  const navigate = useNavigate();
  const location = useLocation();
  const isDesktop = useIsDesktop();
  // The chat's item, which on the desktop stands in a panel beside the chat
  const besideTheChat = useMatch(routes.item(':id')) !== null && isDesktop;

  // The chat's message starts with the item's name: beside the chat the item stays open, and
  // elsewhere the chat replaces it, so that going back opens it again.
  const askAbout = (name: string) => {
    if (besideTheChat) {
      navigate(location.pathname, { replace: true, state: askAboutState(name, location.state) });
    } else {
      navigate(routes.home, { state: askAboutState(name, null) });
    }
  };

  const { dialogNode, showAlert, showConfirm } = useAppDialog();

  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  // The photo's address, null for none, or undefined while the item loads. A new photo has a new
  // version, and so a new address, which loads again.
  const photoVersion = item?.photoVersion;
  const itemPhoto = photoVersion ? itemPictureUrl('photo', itemId, photoVersion) : photoVersion;
  // How the photo at an address ended, which a retry forgets, and the image's key, which a retry
  // changes so that the browser asks again.
  const [photoLoad, setPhotoLoad] = React.useState<{ url: string; loaded: boolean } | null>(null);
  const [photoAttempt, setPhotoAttempt] = React.useState(0);
  const photoLoaded = !!itemPhoto && photoLoad?.url === itemPhoto && photoLoad.loaded;
  const photoFailed = !!itemPhoto && photoLoad?.url === itemPhoto && !photoLoad.loaded;
  // The editor opens only on the photo as it is stored, once it has loaded, or on none.
  const currentPhoto = photoLoaded && itemPhoto ? itemPhoto : '';
  const isBlurOffered = useBackgroundBlurOffered();
  const photoBlur = useItemPhotoBlur(itemId, currentPhoto, photoFailed);
  const originalPhotoVersion = item?.originalPhotoVersion ?? null;
  // The editor turns a blurred photo's original in its place.
  const originalPhoto = useOriginalPhoto(
    itemId,
    originalPhotoVersion,
    isBlurOffered && isPhotoModalOpen,
  );

  useDocumentTitle(item?.name);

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
    return <p className="px-6 text-muted-foreground">Item not found</p>;
  }
  if (item === undefined) {
    if (itemQuery.isError && !itemQuery.isFetching) {
      return (
        <div className="px-6">
          <LoadError
            error={itemQuery.error}
            message="Couldn't load the item."
            onRetry={() => void itemQuery.refetch()}
            testId="item-detail-load-error"
          />
        </div>
      );
    }
    return (
      <div role="status" className="flex flex-col gap-6 px-6">
        <span className="sr-only">Loading…</span>
        <div className="grid grid-cols-2 items-start gap-4">
          <div className="aspect-square w-full animate-pulse rounded-3xl bg-muted" />
          <div className="h-8 w-full animate-pulse rounded-full bg-muted" />
        </div>
      </div>
    );
  }

  const annualUpkeep = item.annualUpkeep;
  // The price, the upkeep and the use of an item of several things are those of one.
  const hasSeveral = item.quantity > 1;
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.daysBetweenUses,
  );
  const container =
    item.storedIn === '' ? undefined : catalog?.find(({ id }) => id === item.storedIn);

  return (
    <div data-test-id="item-detail-page" className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-6 pb-6">
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 items-start gap-4">
            {photoFailed ? (
              <div className="flex aspect-square w-full items-center justify-center rounded-3xl bg-muted px-4">
                {/* An image tells no reason, so the text is the same for every failure. */}
                <LoadError
                  error={null}
                  message="Couldn't load the photo."
                  onRetry={() => {
                    setPhotoLoad(null);
                    setPhotoAttempt((attempt) => attempt + 1);
                  }}
                  testId="item-detail-photo-error"
                />
              </div>
            ) : itemPhoto ? (
              <div className="relative">
                <button
                  type="button"
                  data-test-id="item-detail-photo-button"
                  aria-label={`Open photo for ${item.name}`}
                  // The editor waits for the photo, which it edits as it is stored.
                  disabled={!photoLoaded}
                  onClick={() => setIsPhotoModalOpen(true)}
                  className="group block w-full overflow-hidden rounded-3xl"
                >
                  <img
                    key={photoAttempt}
                    data-test-id="item-detail-photo"
                    src={itemPhoto}
                    alt={item.name}
                    decoding="async"
                    onLoad={() => setPhotoLoad({ url: itemPhoto, loaded: true })}
                    onError={() => setPhotoLoad({ url: itemPhoto, loaded: false })}
                    className={cn(
                      'aspect-square w-full bg-muted object-contain transition duration-150 group-hover:brightness-95',
                      !photoLoaded && 'invisible',
                    )}
                  />
                </button>
                {!photoLoaded && (
                  <div
                    role="status"
                    data-test-id="item-detail-photo-loading"
                    className="absolute inset-0 animate-pulse rounded-3xl bg-muted"
                  >
                    <span className="sr-only">Loading the photo…</span>
                  </div>
                )}
                {isBlurOffered && (
                  <BackgroundBlurButton
                    isBlurred={originalPhotoVersion !== null}
                    status={photoBlur.status}
                    onBlur={photoBlur.blur}
                    onRestore={photoBlur.restore}
                    variant="on-muted"
                    iconOnly
                    testId="item-detail-blur-button"
                    className="absolute right-2 bottom-2"
                  />
                )}
              </div>
            ) : (
              <button
                type="button"
                data-test-id="item-detail-photo-button"
                aria-label={`Add photo for ${item.name}`}
                onClick={() => setIsPhotoModalOpen(true)}
                className="group overflow-hidden rounded-3xl"
              >
                <span className="flex aspect-square w-full flex-col items-center justify-center gap-2 bg-muted text-muted-foreground transition duration-150 group-hover:bg-accent">
                  <ImageIcon className="size-6" aria-hidden="true" />
                  <span className="text-sm">Add photo</span>
                </span>
              </button>
            )}

            <div className="flex flex-col gap-1">
              <h2
                data-test-id="item-detail-name"
                className="font-heading text-2xl font-medium text-balance wrap-anywhere"
              >
                {item.name}
              </h2>
              <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
                <span data-test-id="item-detail-category">
                  {ITEM_CATEGORY_LABELS[item.category]}
                </span>
                <span aria-hidden="true">·</span>
                {item.colors.map((color) => (
                  <span
                    key={color}
                    data-test-id={`item-detail-color-${toColorTestIdPart(color)}`}
                    className="flex items-center gap-1.5"
                  >
                    <span
                      aria-hidden="true"
                      className="color-swatch size-2.5 rounded-full border"
                      style={getItemColorSwatchStyle(color)}
                    />
                    {sentenceCase(color)}
                  </span>
                ))}
                {container && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span data-test-id="item-detail-container">in the {container.name}</span>
                  </>
                )}
              </p>
            </div>
          </div>
          {photoBlur.error && !isPhotoModalOpen && (
            <p
              role="alert"
              data-test-id="item-detail-blur-error"
              className="text-sm text-destructive"
            >
              {photoBlur.error}
            </p>
          )}
          <ItemMarkButtons item={item} testId="item-detail-mark" />
        </div>

        <div className="flex flex-col divide-y divide-border">
          <p className="flex flex-wrap items-baseline gap-x-2 pb-6">
            <span
              data-test-id="item-detail-cost-per-use"
              className="font-heading text-4xl font-medium tabular-nums"
            >
              {costPerUse === null ? '—' : <MoneyAmount usd={costPerUse} />}
            </span>
            <span className="text-muted-foreground">per use</span>
          </p>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 py-6">
            {hasSeveral && (
              <GridFigure label="Quantity" testId="item-detail-quantity">
                {item.quantity}
              </GridFigure>
            )}
            <GridFigure label={hasSeveral ? 'Paid each' : 'Paid'} testId="item-detail-price">
              <MoneyAmount usd={item.purchasePrice || 0} />
            </GridFigure>
            {annualUpkeep > 0 && (
              <GridFigure
                label={hasSeveral ? 'Upkeep each' : 'Upkeep'}
                testId="item-detail-annual-upkeep"
              >
                <MoneyAmount usd={annualUpkeep} suffix="/yr" />
              </GridFigure>
            )}
            <GridFigure label="Owned" testId="item-detail-purchase-date">
              {formatItemAge(item.purchaseDate)}
            </GridFigure>
            <GridFigure
              label={item.category === 'clothing' || item.category === 'footwear' ? 'Worn' : 'Used'}
              testId="item-detail-days-between-uses"
            >
              {getDaysBetweenUsesLabel(item.daysBetweenUses)}
            </GridFigure>
          </dl>
          {item.functions.length > 0 && (
            <ul data-test-id="item-detail-functions" className="flex flex-wrap gap-2 py-6">
              {item.functions.map((fn, index) => (
                <li key={fn.text}>
                  <Badge data-test-id={`item-detail-function-${index + 1}`}>{fn.text}</Badge>
                </li>
              ))}
            </ul>
          )}
          {item.notes.length > 0 && (
            <ul data-test-id="item-detail-notes" className="flex flex-col gap-2 pt-6">
              {item.notes.map((note, index) => (
                <li key={noteKey(note)} data-test-id={`item-detail-note-${index + 1}`}>
                  {note.text}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="flex shrink-0 justify-end gap-2 px-6 pt-2 pb-6">
        <Button
          type="button"
          variant="heather"
          data-test-id="item-detail-ask-button"
          onClick={() => askAbout(item.name)}
          className="flex-1"
        >
          Ask about it
        </Button>
        {/* A round icon button on the phone, a pill with its label on the desktop. */}
        <Button
          type="button"
          variant="secondary"
          data-test-id="item-detail-edit-button"
          onClick={() => setIsEditorOpen(true)}
          className="max-lg:w-11 max-lg:px-0"
        >
          <Pencil aria-hidden="true" />
          <span className="max-lg:sr-only">Edit</span>
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="icon"
          aria-label="Delete"
          data-test-id="delete-item-button"
          onClick={handleDelete}
        >
          <Trash2 aria-hidden="true" />
        </Button>
      </div>

      <ItemEditDialog
        open={isEditorOpen}
        onClose={() => setIsEditorOpen(false)}
        item={item}
        // The fields alone: the photo stays as it is stored, whether it has loaded or not.
        onSave={(fields) =>
          saveItem({ item: { ...item, ...fields }, photo: '', storedPhoto: itemPhoto ?? null })
        }
      />

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        // While a blur's new photo loads, the photo before it.
        photo={currentPhoto || photoBlur.heldPhoto}
        itemName={item.name}
        // A rotation of a blurred photo turns its original, and a new photo drops the blur too.
        onSave={async (photo) => {
          await saveItem({ item, photo, storedPhoto: currentPhoto || null });
        }}
        backgroundBlur={
          isBlurOffered && itemPhoto
            ? {
                isBlurred: originalPhotoVersion !== null,
                original: originalPhoto.data ?? null,
                status: photoBlur.status,
                error: photoBlur.error,
                onBlur: photoBlur.blur,
                onRestore: photoBlur.restore,
              }
            : undefined
        }
      />

      {dialogNode}
    </div>
  );
};

export default ItemDetail;
