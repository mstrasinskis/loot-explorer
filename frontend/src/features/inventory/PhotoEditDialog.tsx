import React from 'react';
import { ImageIcon, RotateCcw, RotateCw } from 'lucide-react';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { useAppDialog } from '../../hooks/useAppDialog';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { Button } from '../../components/ui/button';
import { Dialog, DialogContent, DialogFooter, DialogTitle } from '../../components/ui/dialog';
import { cn } from '../../lib/utils';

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
  const { dialogNode, showAlert } = useAppDialog();
  const [photoDraft, setPhotoDraft] = React.useState(photo);
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false);
  const [isSaving, setIsSaving] = React.useState(false);

  React.useEffect(() => {
    if (open) {
      setPhotoDraft(photo);
    }
  }, [open, photo]);

  const hasDraftPhoto = photoDraft.trim() !== '';
  const hasPhotoChanges = photoDraft.trim() !== photo.trim();
  const canDismiss = !isProcessingPhoto && !isSaving;

  const handleClose = () => {
    if (!canDismiss) return;
    setPhotoDraft(photo);
    onClose();
  };

  const handleCapture = async () => {
    try {
      setIsProcessingPhoto(true);
      const file = await capturePhoto();
      if (file) {
        const base64 = await resizeImage(file);
        setPhotoDraft(base64);
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    } finally {
      setIsProcessingPhoto(false);
    }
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

  const isBusy = isProcessingPhoto || isSaving;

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
