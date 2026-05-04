import React from 'react'
import type { Item } from '../../../db'
import { saveItemWithPhoto } from '../../../itemStore'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../../../itemPurchaseDate'
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils'
import { useAppDialog } from '../../../hooks/useAppDialog'
import { TextField } from '../../fields/TextField'
import PurchaseDateField from '../PurchaseDateField'
import { Button } from '../../ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog'

type BasicSectionDialogProps = {
  open: boolean
  onClose: () => void
  item: Item
  photo: string
}

type Draft = {
  name: string
  description: string
  tags: string
  purchaseDate: string
  purchaseDateInput: ReturnType<typeof normalizePurchaseDateInput>
}

const buildDraft = (item: Item): Draft => ({
  name: item.name,
  description: item.description ?? '',
  tags: item.tags.join(', '),
  purchaseDate: toDateInputValue(item.purchaseDate),
  purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
})

const BasicSectionDialog: React.FC<BasicSectionDialogProps> = ({ open, onClose, item, photo }) => {
  const { dialogNode, showAlert } = useAppDialog()
  const [draft, setDraft] = React.useState<Draft>(() => buildDraft(item))
  const [isSaving, setIsSaving] = React.useState(false)

  React.useEffect(() => {
    if (open) setDraft(buildDraft(item))
  }, [open, item])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      setIsSaving(true)
      await saveItemWithPhoto({
        ...item,
        name: draft.name,
        description: draft.description.trim(),
        tags: draft.tags.split(',').map((t) => t.trim()).filter((t) => t !== ''),
        purchaseDate: parseDateInputValue(draft.purchaseDate),
        purchaseDateInput: draft.purchaseDateInput,
      }, photo)
      onClose()
    } catch (error) {
      console.error('Update error:', error)
      void showAlert({
        title: 'Update failed',
        message: 'The item could not be updated. Please try again.',
        variant: 'danger',
      })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (!next) onClose() }}>
      <DialogContent aria-describedby={undefined} data-test-id="item-basic-edit-dialog" className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Edit basic info</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave} className="space-y-4">
          <TextField
            label="Item Name"
            type="text"
            required
            value={draft.name}
            onChange={(name) => setDraft((d) => ({ ...d, name }))}
            testId="item-basic-edit-name-input"
          />
          <TextField
            label="Description"
            value={draft.description}
            onChange={(description) => setDraft((d) => ({ ...d, description }))}
            testId="item-basic-edit-description-input"
            multiline
            rows={4}
          />
          <TextField
            label="Tags (comma separated)"
            type="text"
            value={draft.tags}
            onChange={(tags) => setDraft((d) => ({ ...d, tags }))}
            testId="item-basic-edit-tags-input"
          />
          <PurchaseDateField
            purchaseDateInput={draft.purchaseDateInput}
            purchaseDate={draft.purchaseDate}
            onChange={(updates) => setDraft((d) => ({ ...d, ...updates }))}
            testIdPrefix="item-basic-edit-purchase-date"
          />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button type="submit" data-test-id="item-basic-edit-save-button" disabled={isSaving}>
              Save
            </Button>
          </DialogFooter>
        </form>
        {dialogNode}
      </DialogContent>
    </Dialog>
  )
}

export default BasicSectionDialog
