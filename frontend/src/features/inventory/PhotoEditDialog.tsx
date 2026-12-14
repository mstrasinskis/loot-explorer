import React from 'react';
import { ImageIcon, RotateCcw, RotateCw } from 'lucide-react';
import { capturePhoto, photoFailureAlert } from '../../utils/capturePhoto';
import { useAppDialog } from '../../hooks/useAppDialog';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { Button } from '../../components/ui/button';
import { Dialog, DialogContent, DialogFooter, DialogTitle } from '../../components/ui/dialog';
import { cn } from '../../lib/utils';
import BackgroundBlurButton, { type BackgroundBlurStatus } from './BackgroundBlurButton';

/**
 * The blur of the photo as it is, which acts at once, apart from the draft
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md).
 */
export type PhotoBackgroundBlur = {
  isBlurred: boolean;
  /**
   * The photo before its blur, a data URL or the page's own address, which a rotation turns in
   * place of the blurred photo, so that saving it drops the blur; null while it loads.
   */
  original: string | null;
  status: BackgroundBlurStatus;
  /** What went wrong with the last blur, in the person's words, or null. */
  error: string | null;
  onBlur: () => void;
  onRestore: () => void;
};

type PhotoEditDialogProps = {
  open: boolean;
  onClose: () => void;
  photo: string;
  itemName: string;
  /**
   * Gets the photo to save, with the quarter turns, clockwise, that it took from the photo as it
   * was, or null for a new photo.
   */
  onSave: (photo: string, quarterTurns: number | null) => Promise<void>;
  /** The blur's button and its state, where the instance offers it for this photo. */
  backgroundBlur?: PhotoBackgroundBlur;
};

type PhotoDraft = {
  /** What the editor shows and saves. */
  photo: string;
  /** The quarter turns, clockwise, from the new photo, or from the photo as it was. */
  turns: number;
  /** A new photo, which replaces the item's, or null. */
  captured: string | null;
};

const unchanged = (photo: string): PhotoDraft => ({ photo, turns: 0, captured: null });

const PhotoEditDialog: React.FC<PhotoEditDialogProps> = ({
  open,
  onClose,
  photo,
  itemName,
  onSave,
  backgroundBlur,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const [draft, setDraft] = React.useState(() => unchanged(photo));
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false);
  const [isSaving, setIsSaving] = React.useState(false);

  // A blur or a restore gives the photo anew, and the draft starts from it.
  React.useEffect(() => {
    if (open) {
      setDraft(unchanged(photo));
    }
  }, [open, photo]);

  const hasPhoto = photo.trim() !== '';
  const hasDraftPhoto = draft.photo.trim() !== '';
  const hasPhotoChanges = draft.captured !== null || draft.turns !== 0;
  const isBlurring = (backgroundBlur?.status ?? null) !== null;
  const canDismiss = !isProcessingPhoto && !isSaving;
  // A rotation turns the photo once from where it came, and a blurred photo's original in its
  // place.
  const rotationSource =
    draft.captured ?? (backgroundBlur?.isBlurred ? backgroundBlur.original : photo);

  const handleClose = () => {
    if (!canDismiss) return;
    setDraft(unchanged(photo));
    onClose();
  };

  const handleCapture = async () => {
    try {
      setIsProcessingPhoto(true);
      const file = await capturePhoto();
      if (file) {
        const captured = await resizeImage(file);
        setDraft({ photo: captured, turns: 0, captured });
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert(photoFailureAlert(error));
    } finally {
      setIsProcessingPhoto(false);
    }
  };

  const handleRotate = async (quarterTurns: number) => {
    if (!hasDraftPhoto || !rotationSource) return;
    const turns = (((draft.turns + quarterTurns) % 4) + 4) % 4;
    try {
      setIsProcessingPhoto(true);
      const rotated =
        turns === 0 ? (draft.captured ?? photo) : await rotateImage(rotationSource, turns);
      setDraft({ photo: rotated, turns, captured: draft.captured });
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
      await onSave(draft.photo, draft.captured === null ? draft.turns : null);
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

  const isBusy = isProcessingPhoto || isSaving || isBlurring;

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
              src={draft.photo}
              alt={itemName}
              className={cn('mx-auto max-h-80 max-w-full rounded-3xl', isBusy && 'animate-pulse')}
            />
          ) : (
            <div className="mx-auto flex aspect-square w-full max-w-80 flex-col items-center justify-center gap-2 rounded-3xl bg-muted text-muted-foreground">
              <ImageIcon className="size-6" aria-hidden="true" />
              <p className="text-sm">No photo yet</p>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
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
              disabled={!hasDraftPhoto || !rotationSource || isBusy}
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
              disabled={!hasDraftPhoto || !rotationSource || isBusy}
            >
              <RotateCw aria-hidden="true" />
            </Button>
            {backgroundBlur && hasPhoto && (
              <BackgroundBlurButton
                isBlurred={backgroundBlur.isBlurred}
                status={backgroundBlur.status}
                onBlur={backgroundBlur.onBlur}
                onRestore={backgroundBlur.onRestore}
                // It acts on the photo as it is, so it waits for the draft to be saved or undone.
                disabled={hasPhotoChanges || isProcessingPhoto || isSaving}
                variant="ghost"
                testId="photo-modal-blur-button"
              />
            )}
          </div>
          {backgroundBlur?.error && (
            <p
              role="alert"
              data-test-id="photo-modal-blur-error"
              className="text-sm text-destructive"
            >
              {backgroundBlur.error}
            </p>
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={handleClose}
              disabled={isProcessingPhoto || isSaving}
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
