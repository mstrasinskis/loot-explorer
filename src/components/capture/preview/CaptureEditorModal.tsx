import type React from 'react'
import type { ItemFormData } from '../../item/itemFormSchema'
import type { ItemContainerOption } from '../../../itemStorageLocation'
import BackLinkButton from '../../app/BackLinkButton'
import ItemEditorForm from '../../item/ItemEditorForm'
import { Button } from '../../ui/button'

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
    <div className="fixed inset-0 z-[60] bg-black/40 backdrop-blur-sm p-4 md:p-8 overflow-y-auto" onClick={onClose}>
      <div className="max-w-4xl mx-auto space-y-6" onClick={(event) => event.stopPropagation()}>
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
    </div>
  )
}

export default CaptureEditorModal
