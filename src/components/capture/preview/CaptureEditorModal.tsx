import type React from 'react'
import type { ItemFormData } from '../../item/itemFormSchema'
import type { ItemContainerOption } from '../../../itemStorageLocation'
import BackLinkButton from '../../app/BackLinkButton'
import ItemEditorForm from '../../item/ItemEditorForm'
import { Button } from '../../ui/button'
import { Dialog, DialogContent, DialogTitle } from '../../ui/dialog'

type CaptureEditorModalProps = {
  editingFormData: ItemFormData | null
  isEditorHydrated: boolean
  hasEditorChanges: boolean
  isEditingPhoto: boolean
  containerOptions: ItemContainerOption[]
  onClose: () => void
  onChange: (updates: Partial<ItemFormData>) => void
  onCapturePhoto: () => Promise<void> | void
  onRotatePhotoLeft: () => Promise<void> | void
  onRotatePhotoRight: () => Promise<void> | void
  onSubmit: (event: React.FormEvent) => void
}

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
    return null
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose()
        }
      }}
    >
      <DialogContent
        showCloseButton={false}
        aria-describedby={undefined}
        overlayProps={{
          className: 'z-[60] bg-black/40 backdrop-blur-sm',
        }}
        className="z-[61] max-h-[calc(100vh-2rem)] w-[calc(100%-2rem)] max-w-4xl overflow-y-auto border-0 bg-transparent p-0 shadow-none md:max-h-[calc(100vh-4rem)]"
      >
        <DialogTitle className="sr-only">Edit captured item</DialogTitle>
        <div className="mx-auto w-full max-w-4xl space-y-6">
        <div className="flex items-center justify-between gap-4">
          <BackLinkButton onClick={onClose} testId="capture-item-edit-back-link" />
          <Button
            type="submit"
            form="capture-item-edit-form"
            data-test-id="capture-item-edit-save-button"
            disabled={!isEditorHydrated || !hasEditorChanges || isEditingPhoto}
            className="rounded-xl bg-blue-600 px-6 py-2 font-bold text-white transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-200 disabled:text-white/80 disabled:shadow-none dark:disabled:bg-slate-700 dark:disabled:text-slate-400"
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
          showSubmitButton={false}
        />
      </div>
      </DialogContent>
    </Dialog>
  )
}

export default CaptureEditorModal
