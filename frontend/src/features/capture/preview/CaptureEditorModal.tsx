import type React from 'react';
import type { ItemFormData } from '../../inventory/itemFormSchema';
import type { ItemContainerOption } from '../../../itemStorageLocation';
import BackLinkButton from '../../../components/app/BackLinkButton';
import ItemEditorForm from '../../inventory/ItemEditorForm';
import { Button } from '../../../components/ui/button';
import { Dialog, DialogContent, DialogTitle } from '../../../components/ui/dialog';

type CaptureEditorModalProps = {
  editingFormData: ItemFormData | null;
  isEditorHydrated: boolean;
  hasEditorChanges: boolean;
  isEditingPhoto: boolean;
  containerOptions: ItemContainerOption[];
  onClose: () => void;
  onChange: (updates: Partial<ItemFormData>) => void;
  onCapturePhoto: () => Promise<void> | void;
  onRotatePhotoLeft: () => Promise<void> | void;
  onRotatePhotoRight: () => Promise<void> | void;
  onSubmit: (event: React.FormEvent) => void;
};

const CaptureEditorModal: React.FC<CaptureEditorModalProps> = ({
  editingFormData,
  isEditorHydrated,
  hasEditorChanges,
  isEditingPhoto,
  containerOptions,
  onClose,
  onChange,
  onCapturePhoto,
  onRotatePhotoLeft,
  onRotatePhotoRight,
  onSubmit,
}) => {
  if (!editingFormData) {
    return null;
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <DialogContent aria-describedby={undefined}>
        <DialogTitle>
          <span className="sr-only">Edit captured item</span>
        </DialogTitle>
        <div className="max-h-[calc(100vh-8rem)] overflow-y-auto">
          <div className="mx-auto w-full max-w-4xl space-y-6">
            <div className="flex items-center justify-between gap-4">
              <BackLinkButton onClick={onClose} testId="capture-item-edit-back-link" />
              <Button
                type="submit"
                form="capture-item-edit-form"
                data-test-id="capture-item-edit-save-button"
                disabled={!isEditorHydrated || !hasEditorChanges || isEditingPhoto}
                variant="default"
              >
                Apply Changes
              </Button>
            </div>
            <ItemEditorForm
              formData={editingFormData}
              isProcessingPhoto={isEditingPhoto}
              onChange={onChange}
              onCapturePhoto={onCapturePhoto}
              onRotatePhotoLeft={onRotatePhotoLeft}
              onRotatePhotoRight={onRotatePhotoRight}
              onSubmit={onSubmit}
              submitLabel="Apply Changes"
              containerOptions={containerOptions}
              testIdPrefix="capture-item-edit"
              layout="split"
              navigationMode="select"
              showSubmitButton={false}
            />
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default CaptureEditorModal;
