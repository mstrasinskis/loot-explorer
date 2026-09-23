import React from 'react';
import { ArrowUturnLeftIcon, ArrowUturnRightIcon, PhotoIcon } from '@heroicons/react/24/outline';
import { useCamera } from '../../hooks/useCamera';
import { useAppDialog } from '../../hooks/useAppDialog';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { MAX_IMAGE_SIZE } from '../../constants';
import { Button } from '../../components/ui/button';
import { Dialog, DialogContent, DialogTitle } from '../../components/ui/dialog';

type PhotoEditDialogProps = {
  open: boolean;
  onClose: () => void;
  photo: string;
  itemName: string;
  onSave: (photo: string, totalQuarterTurns: number) => Promise<void>;
};

const PhotoEditDialog: React.FC<PhotoEditDialogProps> = ({
  open,
  onClose,
  photo,
  itemName,
  onSave,
}) => {
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const [photoDraft, setPhotoDraft] = React.useState(photo);
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false);
  const [isSaving, setIsSaving] = React.useState(false);
  const [totalQuarterTurns, setTotalQuarterTurns] = React.useState(0);

  React.useEffect(() => {
    if (open) {
      setPhotoDraft(photo);
      setTotalQuarterTurns(0);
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

  const handleRotate = async (quarterTurns: number) => {
    if (!hasDraftPhoto) return;
    try {
      setIsProcessingPhoto(true);
      setPhotoDraft(await rotateImage(photoDraft, quarterTurns));
      setTotalQuarterTurns((prev) => prev + quarterTurns);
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
      await onSave(photoDraft, totalQuarterTurns);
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

  return (
    <>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          if (!o) handleClose();
        }}
      >
        <DialogContent aria-describedby={undefined}>
          <DialogTitle>
            <span className="sr-only">{itemName} photo</span>
          </DialogTitle>
          <div className="relative flex max-h-full w-full flex-col gap-4">
            <div className="relative flex min-h-[320px] items-center justify-center p-4 md:min-h-[420px] md:p-8">
              {hasDraftPhoto ? (
                <div className="size-[240px] overflow-hidden rounded-full shadow-2xl">
                  <img src={photoDraft} alt={itemName} className="h-full w-full object-cover" />
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center gap-4 text-center text-slate-300">
                  <PhotoIcon className="h-20 w-20" aria-hidden="true" />
                  <div className="space-y-2">
                    <p className="text-lg font-black uppercase tracking-[0.24em]">No photo yet</p>
                    <p className="text-sm font-medium text-slate-400">Capture one below.</p>
                  </div>
                </div>
              )}
              {(isProcessingPhoto || isSaving) && (
                <div className="absolute inset-0 flex items-center justify-center bg-slate-950/45 backdrop-blur-sm">
                  <div className="h-10 w-10 animate-spin rounded-full border-2 border-white border-t-transparent"></div>
                </div>
              )}
            </div>
            <div className="flex flex-col gap-4 border-t border-white/10 bg-white/10 p-4 backdrop-blur-sm md:flex-row md:items-center md:justify-between">
              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  data-test-id="photo-modal-capture-button"
                  onClick={() => {
                    void handleCapture();
                  }}
                  disabled={isProcessingPhoto || isSaving}
                >
                  {hasDraftPhoto ? 'Replace Photo' : 'Add Photo'}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  data-test-id="photo-modal-rotate-left-button"
                  onClick={() => {
                    void handleRotate(-1);
                  }}
                  disabled={!hasDraftPhoto || isProcessingPhoto || isSaving}
                >
                  <ArrowUturnLeftIcon className="h-5 w-5" aria-hidden="true" />
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  data-test-id="photo-modal-rotate-right-button"
                  onClick={() => {
                    void handleRotate(1);
                  }}
                  disabled={!hasDraftPhoto || isProcessingPhoto || isSaving}
                >
                  <ArrowUturnRightIcon className="h-5 w-5" aria-hidden="true" />
                </Button>
              </div>
              <Button
                type="button"
                data-test-id="photo-modal-save-button"
                onClick={() => {
                  void handleSave();
                }}
                disabled={!hasPhotoChanges || isProcessingPhoto || isSaving}
              >
                Save Photo
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
      {dialogNode}
    </>
  );
};

export default PhotoEditDialog;
