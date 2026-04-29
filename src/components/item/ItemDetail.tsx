import React from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { PauseCircleIcon, XMarkIcon } from '@heroicons/react/24/solid';
import { ArrowUturnLeftIcon, ArrowUturnRightIcon, PhotoIcon } from '@heroicons/react/24/outline';
import { getAnnualUsageFrequencyLabel } from '../../annualUsageFrequency';
import { calculateCostPerUse, calculateRealMonthlyCost } from '../../utils/itemCostUtils';
import ColorSwatch from './ColorSwatch';
import { getItemSizeDisplayName } from '../../itemSize';
import ItemTagChip from './ItemTagChip';
import BackLinkButton from '../app/BackLinkButton';
import PresentBadge from './PresentBadge';
import ContainerBadge from './ContainerBadge';
import { deleteItemWithPhoto, getItemById, getItemPhoto, saveItemWithPhoto, updateItemUsageHistory } from '../../itemStore';
import { formatItemPurchasePrice } from '../../itemPresent';
import { isItemOwnerMe } from '../../itemOwner';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';
import { appendUsageHistoryEntry, isUsagePaused, type UsageHistoryEventType } from '../../usageHistory';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useCamera } from '../../hooks/useCamera';
import { MAX_IMAGE_SIZE } from '../../constants';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { Button } from '../ui/button';
import { Card } from '../ui/card';

const ItemDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(async () => getItemById(id || ''), [id]);
  const itemPhoto = useLiveQuery(async () => (await getItemPhoto(id || ''))?.photo ?? null, [id]);
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);
  const [photoDraft, setPhotoDraft] = React.useState('');
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false);
  const [isSavingPhoto, setIsSavingPhoto] = React.useState(false);

  const currentPhoto = itemPhoto ?? '';
  const hasDraftPhoto = photoDraft.trim() !== '';
  const hasPhotoChanges = photoDraft.trim() !== currentPhoto.trim();
  const canDismissPhotoModal = !isProcessingPhoto && !isSavingPhoto;

  const openPhotoModal = React.useCallback(() => {
    setPhotoDraft(currentPhoto);
    setIsPhotoModalOpen(true);
  }, [currentPhoto]);

  const closePhotoModal = React.useCallback(() => {
    if (!canDismissPhotoModal) {
      return;
    }

    setPhotoDraft(currentPhoto);
    setIsPhotoModalOpen(false);
  }, [canDismissPhotoModal, currentPhoto]);

  React.useEffect(() => {
    if (!isPhotoModalOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (
        event.key !== 'Escape' ||
        event.defaultPrevented ||
        event.repeat ||
        event.isComposing ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey ||
        event.shiftKey
      ) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      closePhotoModal();
    };

    window.addEventListener('keydown', handleKeyDown, true);

    return () => {
      window.removeEventListener('keydown', handleKeyDown, true);
    };
  }, [closePhotoModal, isPhotoModalOpen]);

  const handleCapturePhoto = async () => {
    try {
      setIsProcessingPhoto(true);
      const file = await capturePhoto();
      if (file) {
        const base64 = await resizeImage(file, MAX_IMAGE_SIZE);
        setPhotoDraft(base64);
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsProcessingPhoto(false);
    }
  };

  const handleRotatePhoto = async (quarterTurns: number) => {
    if (!hasDraftPhoto) {
      return;
    }

    try {
      setIsProcessingPhoto(true);
      const rotatedPhoto = await rotateImage(photoDraft, quarterTurns);
      setPhotoDraft(rotatedPhoto);
    } catch (error) {
      console.error('Photo rotation error:', error);
      void showAlert({
        title: 'Photo rotation failed',
        message: 'The photo could not be rotated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsProcessingPhoto(false);
    }
  };

  const handleSavePhoto = async () => {
    if (!item || !hasPhotoChanges) {
      return;
    }

    try {
      setIsSavingPhoto(true);
      await saveItemWithPhoto(item, photoDraft);
      setIsPhotoModalOpen(false);
    } catch (error) {
      console.error('Photo save error:', error);
      void showAlert({
        title: 'Photo update failed',
        message: 'The photo could not be updated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsSavingPhoto(false);
    }
  };

  const handleDelete = async () => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This removes the item and its photo from your collection.',
      variant: 'danger',
      confirmLabel: 'Delete',
    });

    if (!shouldDelete) {
      return;
    }

    await deleteItemWithPhoto(id || '');
    navigate('/');
  };

  const appendUsageEvent = async (eventType: UsageHistoryEventType) => {
    if (!item) return;

    await updateItemUsageHistory(item.id, appendUsageHistoryEntry(item.usageHistory, eventType));
  };

  if (item === undefined || itemPhoto === undefined) return <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>;
  if (item === null) return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;

  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
  const isPaused = isUsagePaused(item.usageHistory);
  const realMonthlyCost = calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate, annualUpkeep);
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.annualUsageFrequency,
    undefined,
    item.usageHistory,
  );

  return (
    <div data-test-id="item-detail-page" className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <BackLinkButton to="/" testId="back-to-collection-link" />
        <div className="flex flex-wrap justify-end gap-3">
          <Button
            asChild
            variant="secondary"
            className="theme-button-secondary rounded-xl px-6 py-2 font-bold transition-all"
          >
            <Link
              to={`/edit/${item.id}`}
              data-test-id="edit-item-link"
            >
              Edit
            </Link>
          </Button>
          {isPaused && (
            <Button
              type="button"
              data-test-id="item-detail-just-used-button"
              onClick={() => {
                void appendUsageEvent('single-use')
              }}
              className="rounded-xl bg-emerald-50 px-6 py-2 font-bold text-emerald-700 transition-all hover:bg-emerald-100 dark:bg-emerald-950/50 dark:text-emerald-200 dark:hover:bg-emerald-900/60"
            >
              Just Used
            </Button>
          )}
          <Button
            type="button"
            variant="secondary"
            data-test-id="item-detail-toggle-usage-button"
            onClick={() => {
              void appendUsageEvent(isPaused ? 'resume' : 'pause')
            }}
            className="rounded-xl bg-slate-100 px-6 py-2 font-bold text-slate-700 transition-all hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
          >
            {isPaused ? 'Resume Usage' : 'Pause Usage'}
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={handleDelete}
            data-test-id="delete-item-button"
            className="bg-red-50 hover:bg-red-100 text-red-600 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Delete
          </Button>
        </div>
      </div>

      <Card className="theme-surface relative overflow-hidden rounded-3xl py-0 shadow-xl">
        {item.isPresent && (
          <PresentBadge testId="item-detail-present-badge" className="left-4 top-4 md:left-6 md:top-6" />
        )}
        {item.isContainer && (
          <ContainerBadge
            testId="item-detail-container-badge"
            className={item.isPresent ? 'left-16 top-4 md:left-[4.75rem] md:top-6' : 'left-4 top-4 md:left-6 md:top-6'}
          />
        )}
        <div className="grid md:grid-cols-2 gap-0">
          {/* Photo */}
          <div className="flex items-center justify-center p-6 min-h-[300px]">
            <div className="relative w-full max-w-[520px] aspect-square rounded-full overflow-hidden shadow-2xl">
              <Button
                type="button"
                variant="ghost"
                data-test-id="item-detail-photo-button"
                aria-label={itemPhoto ? `Open photo for ${item.name}` : `Add photo for ${item.name}`}
                onClick={openPhotoModal}
                className="group block h-full w-full focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-400/70 focus-visible:ring-offset-4 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-950"
              >
                {itemPhoto ? (
                  <>
                    <img data-test-id="item-detail-photo" src={itemPhoto} alt={item.name} className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]" />
                    <span className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-center bg-gradient-to-t from-slate-950/70 via-slate-950/10 to-transparent px-6 py-5 text-[11px] font-black uppercase tracking-[0.24em] text-white opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-visible:opacity-100">
                      View or edit photo
                    </span>
                  </>
                ) : (
                  <div className="flex h-full w-full flex-col items-center justify-center gap-4 bg-slate-100 text-slate-500 transition-colors group-hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:group-hover:bg-slate-700">
                    <PhotoIcon className="h-16 w-16" aria-hidden="true" />
                    <span className="text-sm font-black uppercase tracking-[0.24em]">Add photo</span>
                  </div>
                )}
              </Button>
              {isPaused && (
                <div data-test-id="item-detail-paused-overlay" className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-full bg-slate-950/55 text-white">
                  <PauseCircleIcon className="h-28 w-28 drop-shadow-xl" aria-hidden="true" />
                </div>
              )}
            </div>
          </div>

          {/* Details */}
          <div className="p-8 flex h-full flex-col gap-6">
            <div>
              <div className="flex items-center gap-3">
                <ColorSwatch color={item.color} testId="item-detail-color" className="h-5 w-5 shrink-0" />
                <h1 data-test-id="item-detail-name" className="theme-heading min-w-0 text-3xl font-black leading-tight tracking-tight">
                  {item.name}
                </h1>
              </div>
              {item.description && (
                <p data-test-id="item-detail-description" className="mt-2 font-medium leading-relaxed text-slate-600 dark:text-slate-300">
                  {item.description}
                </p>
              )}
              <div data-test-id="item-detail-tags" className="flex flex-wrap gap-2 mt-3">
                {item.tags.map(tag => (
                  <ItemTagChip key={tag} tag={tag} />
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <span
                data-test-id="item-detail-size"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {getItemSizeDisplayName(item.size)}
              </span>
              <span
                data-test-id="item-detail-material"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {item.material}
              </span>
              <span
                data-test-id="item-detail-weight"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {item.weight ? `${item.weight} kg` : 'N/A'}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-6 border-t border-slate-50 pt-4 dark:border-slate-800 sm:grid-cols-2">
              {!isItemOwnerMe(item.owner) && (
                <DetailField label="Owner" value={item.owner} testId="item-detail-owner" />
              )}
              <DetailField label="Estimated Price (USD)" value={formatItemPurchasePrice(item.purchasePrice || 0, item.isPresent === true)} testId="item-detail-price" />
              <DetailField label="Annual Upkeep" value={`$${annualUpkeep.toFixed(2)}/yr`} testId="item-detail-annual-upkeep" />
              <DetailField label="Usage Frequency" value={getAnnualUsageFrequencyLabel(item.annualUsageFrequency)} testId="item-detail-annual-usage-frequency" />
              <DetailField label="Purchase Date" value={new Date(item.purchaseDate).toLocaleDateString()} testId="item-detail-purchase-date" />
              <DetailField label="Cost Per Use" value={`$${costPerUse.toFixed(2)}/use`} testId="item-detail-cost-per-use" />
            </div>

            {(!item.isPresent || annualUpkeep > 0) && (
              <div className="mt-auto space-y-4 border-t border-slate-50 pt-6 dark:border-slate-800">
                <DetailField label="Real Monthly Cost" value={`$${realMonthlyCost.toFixed(2)}/mo`} testId="item-detail-monthly-cost" />
              </div>
            )}
          </div>
        </div>

        <div className="pointer-events-none absolute right-4 top-4 z-10 text-right text-[9px] font-black uppercase tracking-[0.18em] text-slate-300/80 dark:text-slate-600 md:bottom-4 md:left-4 md:right-auto md:top-auto md:text-left">
          <span className="block leading-none">Created</span>
          <span data-test-id="item-detail-created" className="block normal-case tracking-normal text-slate-400/80 dark:text-slate-500">
            {new Date(item.creationTime).toLocaleDateString()}
          </span>
        </div>
      </Card>
      {isPhotoModalOpen && (
        <div
          data-test-id="item-detail-photo-modal"
          className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-md md:p-8"
          role="dialog"
          aria-modal="true"
          aria-label={`${item.name} photo`}
          onClick={closePhotoModal}
        >
          <div className="relative flex max-h-full w-full max-w-5xl flex-col gap-4" onClick={(event) => event.stopPropagation()}>
            <Button
              type="button"
              variant="ghost"
              data-test-id="item-detail-photo-modal-close"
              aria-label="Close photo modal"
              onClick={closePhotoModal}
              disabled={!canDismissPhotoModal}
              className="absolute right-3 top-3 z-10 flex h-11 w-11 items-center justify-center rounded-full bg-slate-950/70 text-white shadow-lg transition hover:bg-slate-950/85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/80 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <XMarkIcon className="h-6 w-6" aria-hidden="true" />
            </Button>
            <div className="overflow-hidden rounded-[2rem] border border-white/10 bg-slate-950/70 shadow-2xl">
              <div className="relative flex min-h-[320px] items-center justify-center p-4 md:min-h-[420px] md:p-8">
                {hasDraftPhoto ? (
                  <img
                    data-test-id="item-detail-photo-modal-image"
                    src={photoDraft}
                    alt={item.name}
                    className="max-h-[70vh] w-full object-contain"
                  />
                ) : (
                  <div
                    data-test-id="item-detail-photo-modal-empty"
                    className="flex flex-col items-center justify-center gap-4 text-center text-slate-300"
                  >
                    <PhotoIcon className="h-20 w-20" aria-hidden="true" />
                    <div className="space-y-2">
                      <p className="text-lg font-black uppercase tracking-[0.24em]">No photo yet</p>
                      <p className="text-sm font-medium text-slate-400">Add one here instead of using the edit form.</p>
                    </div>
                  </div>
                )}
                {(isProcessingPhoto || isSavingPhoto) && (
                  <div className="absolute inset-0 flex items-center justify-center bg-slate-950/45 backdrop-blur-sm">
                    <div className="h-10 w-10 animate-spin rounded-full border-2 border-white border-t-transparent"></div>
                  </div>
                )}
              </div>

              <div className="flex flex-col gap-4 border-t border-white/10 bg-white/10 p-4 backdrop-blur-sm md:flex-row md:items-center md:justify-between">
                <div className="flex flex-wrap gap-3">
                  <Button
                    type="button"
                    data-test-id="item-detail-photo-modal-capture-button"
                    onClick={() => {
                      void handleCapturePhoto();
                    }}
                    disabled={isProcessingPhoto || isSavingPhoto}
                    className="rounded-2xl bg-white px-5 py-3 text-sm font-black uppercase tracking-widest text-slate-950 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {hasDraftPhoto ? 'Replace Photo' : 'Add Photo'}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    data-test-id="item-detail-photo-modal-rotate-left-button"
                    onClick={() => {
                      void handleRotatePhoto(-1);
                    }}
                    disabled={!hasDraftPhoto || isProcessingPhoto || isSavingPhoto}
                    className="inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-white/20 bg-white/10 text-white transition hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <ArrowUturnLeftIcon className="h-5 w-5" aria-hidden="true" />
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    data-test-id="item-detail-photo-modal-rotate-right-button"
                    onClick={() => {
                      void handleRotatePhoto(1);
                    }}
                    disabled={!hasDraftPhoto || isProcessingPhoto || isSavingPhoto}
                    className="inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-white/20 bg-white/10 text-white transition hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <ArrowUturnRightIcon className="h-5 w-5" aria-hidden="true" />
                  </Button>
                </div>
                <Button
                  type="button"
                  data-test-id="item-detail-photo-modal-save-button"
                  onClick={() => {
                    void handleSavePhoto();
                  }}
                  disabled={!hasPhotoChanges || isProcessingPhoto || isSavingPhoto}
                  className="rounded-2xl bg-blue-600 px-5 py-3 text-sm font-black uppercase tracking-widest text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-300 disabled:text-white/80"
                >
                  Save Photo
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
      {dialogNode}
    </div>
  );
};

const DetailField = ({ label, value, testId }: { label: string, value: string, testId: string }) => (
  <div className="space-y-1">
    <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">{label}</span>
    <p data-test-id={testId} className="theme-heading truncate font-bold capitalize">{value || 'N/A'}</p>
  </div>
);

export default ItemDetail;
