import React from 'react';
import { ImageIcon, RotateCcw, RotateCw } from 'lucide-react';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { useAppDialog } from '../../hooks/useAppDialog';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { Button } from '../../components/ui/button';
import { Dialog, DialogContent, DialogFooter, DialogTitle } from '../../components/ui/dialog';
import { cn } from '../../lib/utils';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { checkPhoto, PhotoCheckError } from './photoCheckApi';

type PhotoEditDialogProps = {
  open: boolean;
  onClose: () => void;
  photo: string;
  itemName: string;
  onSave: (photo: string) => Promise<void>;
};

const PhotoEditDialog: React.FC<PhotoEditDialogProps> = ({
  open,
  onClose,
  photo,
  itemName,
  onSave,
}) => {
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const [photoDraft, setPhotoDraft] = React.useState(photo);
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false);
  const [isCheckingPhoto, setIsCheckingPhoto] = React.useState(false);
  // What the privacy check of the new photo cost, or null before one
  const [checkCostCents, setCheckCostCents] = React.useState<number | null>(null);
  const [isSaving, setIsSaving] = React.useState(false);

  React.useEffect(() => {
    if (open) {
      setPhotoDraft(photo);
      setCheckCostCents(null);
    }
  }, [open, photo]);

  const hasDraftPhoto = photoDraft.trim() !== '';
  const hasPhotoChanges = photoDraft.trim() !== photo.trim();
  const canDismiss = !isProcessingPhoto && !isCheckingPhoto && !isSaving;

  const handleClose = () => {
    if (!canDismiss) return;
    setPhotoDraft(photo);
    onClose();
  };

  // A new photo becomes the draft only once the privacy check accepted it, so that the editor
  // never keeps or saves a photo that shows personal data. A failed check offers to send the same
  // photo again, and the draft stays as it was meanwhile.
  const keepCheckedPhoto = async (candidate: string): Promise<void> => {
    let failure: PhotoCheckError;
    try {
      setIsCheckingPhoto(true);
      const { costCents } = await checkPhoto(candidate);
      setPhotoDraft(candidate);
      setCheckCostCents(costCents);
      return;
    } catch (error) {
      if (!(error instanceof PhotoCheckError)) throw error;
      failure = error;
    } finally {
      setIsCheckingPhoto(false);
    }
    if (!failure.retryable) {
      await showAlert({ title: 'Photo not accepted', message: failure.message, variant: 'danger' });
      return;
    }
    const retry = await showConfirm({
      title: 'Photo not checked',
      message: failure.message,
      confirmLabel: 'Try again',
    });
    if (retry) await keepCheckedPhoto(candidate);
  };

  const handleCapture = async () => {
    let candidate: string | null = null;
    try {
      setIsProcessingPhoto(true);
      const file = await capturePhoto();
      if (file) {
        candidate = await resizeImage(file);
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    } finally {
      setIsProcessingPhoto(false);
    }
    if (candidate !== null) await keepCheckedPhoto(candidate);
  };

  const handleRotate = async (quarterTurns: number) => {
    if (!hasDraftPhoto) return;
    try {
      setIsProcessingPhoto(true);
      setPhotoDraft(await rotateImage(photoDraft, quarterTurns));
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

  const handleSave = async () => {
    if (!hasPhotoChanges) return;
    try {
      setIsSaving(true);
      await onSave(photoDraft);
      onClose();
    } catch (error) {
      console.error('Photo save error:', error);
      void showAlert({
        title: 'Photo update failed',
        message: 'The photo could not be updated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const isBusy = isProcessingPhoto || isCheckingPhoto || isSaving;

  return (
    <>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          if (!o) handleClose();
        }}
      >
        <DialogContent aria-describedby={undefined}>
          {/* Clear of the close button in the corner. */}
          <DialogTitle className="pr-10 wrap-anywhere">{itemName} photo</DialogTitle>
          {hasDraftPhoto ? (
            // The whole photo, uncropped, so that a rotation shows what it saves.
            <img
              src={photoDraft}
              alt={itemName}
              className={cn('mx-auto max-h-80 max-w-full rounded-3xl', isBusy && 'animate-pulse')}
            />
          ) : (
            <div className="flex aspect-2/1 w-full flex-col items-center justify-center gap-2 rounded-3xl bg-muted text-muted-foreground">
              <ImageIcon className="size-6" aria-hidden="true" />
              <p className="text-sm">No photo yet</p>
            </div>
          )}
          {isCheckingPhoto ? (
            <p
              role="status"
              data-test-id="photo-modal-check-progress"
              className="animate-pulse text-sm text-muted-foreground"
            >
              Checking the photo for personal data…
            </p>
          ) : (
            showAiCosts &&
            checkCostCents !== null && (
              <p
                data-test-id="photo-modal-check-cost"
                className="text-right text-sm text-muted-foreground"
              >
                Privacy check {formatAiCost(checkCostCents)}
              </p>
            )
          )}
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              data-test-id="photo-modal-capture-button"
              onClick={() => {
                void handleCapture();
              }}
              disabled={isBusy}
            >
              {hasDraftPhoto ? 'Replace photo' : 'Add photo'}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Rotate left"
              data-test-id="photo-modal-rotate-left-button"
              onClick={() => {
                void handleRotate(-1);
              }}
              disabled={!hasDraftPhoto || isBusy}
            >
              <RotateCcw aria-hidden="true" />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Rotate right"
              data-test-id="photo-modal-rotate-right-button"
              onClick={() => {
                void handleRotate(1);
              }}
              disabled={!hasDraftPhoto || isBusy}
            >
              <RotateCw aria-hidden="true" />
            </Button>
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={handleClose}
              disabled={isBusy}
              data-test-id="photo-modal-cancel-button"
            >
              Cancel
            </Button>
            <Button
              type="button"
              data-test-id="photo-modal-save-button"
              onClick={() => {
                void handleSave();
              }}
              disabled={!hasPhotoChanges || isBusy}
            >
              {isSaving ? 'Saving…' : 'Save'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {dialogNode}
    </>
  );
};

export default PhotoEditDialog;
