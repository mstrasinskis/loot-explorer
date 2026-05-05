import React from 'react'
import type { Item } from '../../../db'
import { saveItemWithPhoto } from '../../../itemStore'
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'
import { normalizeAnnualUsageFrequency, type AnnualUsageFrequency } from '../../../annualUsageFrequency'
import { PRESENT_LABEL } from '../../../itemPresent'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../../../itemPurchaseDate'
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils'
import { useAppDialog } from '../../../hooks/useAppDialog'
import PurchaseDateField from '../PurchaseDateField'
import { MoneyNumberField } from '../../fields/MoneyNumberField'
import AnnualUsageFrequencyField from '../AnnualUsageFrequencyField'
import PresentIcon from '../PresentIcon'
import PresentToggle from '../PresentToggle'
import { Button } from '../../ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog'
import { getNullableNumber, getNumberInputValue } from './sectionEditUtils'

type CostUsageSectionDialogProps = {
  open: boolean
  onClose: () => void
  item: Item
  photo: string
  onSave?: (item: Item, photo: string) => Promise<void>
}

type Draft = {
  isPresent: boolean
  purchasePrice: string
  annualUpkeep: string
  annualUsageFrequency: AnnualUsageFrequency
  purchaseDate: string
  purchaseDateInput: ReturnType<typeof normalizePurchaseDateInput>
}

const buildDraft = (item: Item): Draft => ({
  isPresent: item.isPresent === true,
  purchasePrice: item.purchasePrice.toString(),
  annualUpkeep: item.annualUpkeep.toString(),
  annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
  purchaseDate: toDateInputValue(item.purchaseDate),
  purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
})

const CostUsageSectionDialog: React.FC<CostUsageSectionDialogProps> = ({ open, onClose, item, photo, onSave }) => {
  const { dialogNode, showAlert } = useAppDialog()
  const [draft, setDraft] = React.useState<Draft>(() => buildDraft(item))
  const [isSaving, setIsSaving] = React.useState(false)

  React.useEffect(() => {
    if (open) setDraft(buildDraft(item))
  }, [open, item])

  const handlePresentToggle = (isPresent: boolean) => {
    setDraft((d) => ({
      ...d,
      isPresent,
      purchasePrice: isPresent ? '0' : d.purchasePrice,
    }))
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      setIsSaving(true)
      const updatedItem = {
        ...item,
        isPresent: draft.isPresent,
        purchasePrice: draft.isPresent ? 0 : parseFloat(draft.purchasePrice) || 0,
        annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
        annualUsageFrequency: normalizeAnnualUsageFrequency(draft.annualUsageFrequency),
        purchaseDate: parseDateInputValue(draft.purchaseDate),
        purchaseDateInput: draft.purchaseDateInput,
      }
      await (onSave ? onSave(updatedItem, photo) : saveItemWithPhoto(updatedItem, photo))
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
      <DialogContent aria-describedby={undefined} data-test-id="item-cost-edit-dialog" className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Edit cost & usage</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <div className="mb-2 flex items-center justify-between gap-3">
              <span className="text-sm font-medium text-slate-700 dark:text-slate-300">Price (USD)</span>
              <PresentToggle
                value={draft.isPresent}
                onChange={handlePresentToggle}
                testId="item-cost-edit-present-toggle"
              />
            </div>
            {draft.isPresent ? (
              <div
                data-test-id="item-cost-edit-present-label"
                className="theme-input-soft flex w-full items-center gap-3 rounded-2xl p-4 font-bold text-amber-800 dark:text-amber-200"
              >
                <PresentIcon className="h-5 w-5 text-amber-500 dark:text-amber-300" />
                <span>{PRESENT_LABEL}</span>
              </div>
            ) : (
              <MoneyNumberField
                step={0.01}
                min={0}
                value={getNullableNumber(draft.purchasePrice)}
                onChange={(purchasePrice) => setDraft((d) => ({ ...d, purchasePrice: getNumberInputValue(purchasePrice) }))}
                testId="item-cost-edit-price-input"
              />
            )}
          </div>
          <MoneyNumberField
            label="Annual Upkeep"
            step={1}
            min={0}
            value={getNullableNumber(draft.annualUpkeep)}
            onChange={(annualUpkeep) => setDraft((d) => ({ ...d, annualUpkeep: getNumberInputValue(annualUpkeep) }))}
            testId="item-cost-edit-annual-upkeep-input"
          />
          <PurchaseDateField
            purchaseDateInput={draft.purchaseDateInput}
            purchaseDate={draft.purchaseDate}
            onChange={(updates) => setDraft((d) => ({ ...d, ...updates }))}
            testIdPrefix="item-cost-edit-purchase-date"
          />
          <AnnualUsageFrequencyField
            value={normalizeAnnualUsageFrequency(draft.annualUsageFrequency)}
            onChange={(annualUsageFrequency) => setDraft((d) => ({ ...d, annualUsageFrequency }))}
            testIdPrefix="item-cost-edit-annual-usage-frequency"
            control="slider"
          />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button type="submit" data-test-id="item-cost-edit-save-button" disabled={isSaving}>
              Save
            </Button>
          </DialogFooter>
        </form>
        {dialogNode}
      </DialogContent>
    </Dialog>
  )
}

export default CostUsageSectionDialog
