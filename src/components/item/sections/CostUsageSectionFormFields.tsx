import React from 'react'
import type { Item } from '../../../db'
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'
import { normalizeAnnualUsageFrequency, type AnnualUsageFrequency } from '../../../annualUsageFrequency'
import { PRESENT_LABEL } from '../../../itemPresent'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../../../itemPurchaseDate'
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils'
import PurchaseDateField from '../PurchaseDateField'
import { MoneyNumberField } from '../../fields/MoneyNumberField'
import AnnualUsageFrequencyField from '../AnnualUsageFrequencyField'
import PresentIcon from '../PresentIcon'
import PresentToggle from '../PresentToggle'
import { getNullableNumber, getNumberInputValue } from './sectionEditUtils'

export type CostUsageDraft = {
  isPresent: boolean
  purchasePrice: string
  annualUpkeep: string
  annualUsageFrequency: AnnualUsageFrequency
  purchaseDate: string
  purchaseDateInput: ReturnType<typeof normalizePurchaseDateInput>
}

export const buildCostUsageDraft = (item: Item): CostUsageDraft => ({
  isPresent: item.isPresent === true,
  purchasePrice: item.purchasePrice.toString(),
  annualUpkeep: item.annualUpkeep.toString(),
  annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
  purchaseDate: toDateInputValue(item.purchaseDate),
  purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
})

export const costUsageDraftToUpdates = (draft: CostUsageDraft): Partial<Item> => ({
  isPresent: draft.isPresent,
  purchasePrice: draft.isPresent ? 0 : parseFloat(draft.purchasePrice) || 0,
  annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
  annualUsageFrequency: normalizeAnnualUsageFrequency(draft.annualUsageFrequency),
  purchaseDate: parseDateInputValue(draft.purchaseDate),
  purchaseDateInput: draft.purchaseDateInput,
})

type CostUsageSectionFormFieldsProps = {
  draft: CostUsageDraft
  onChange: (draft: CostUsageDraft) => void
  className?: string
}

const CostUsageSectionFormFields: React.FC<CostUsageSectionFormFieldsProps> = ({ draft, onChange, className }) => {
  const handlePresentToggle = (isPresent: boolean) => {
    onChange({ ...draft, isPresent, purchasePrice: isPresent ? '0' : draft.purchasePrice })
  }

  return (
    <div className={className ?? 'space-y-4'}>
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
            onChange={(purchasePrice) => onChange({ ...draft, purchasePrice: getNumberInputValue(purchasePrice) })}
            testId="item-cost-edit-price-input"
          />
        )}
      </div>
      <MoneyNumberField
        label="Annual Upkeep"
        step={1}
        min={0}
        value={getNullableNumber(draft.annualUpkeep)}
        onChange={(annualUpkeep) => onChange({ ...draft, annualUpkeep: getNumberInputValue(annualUpkeep) })}
        testId="item-cost-edit-annual-upkeep-input"
      />
      <PurchaseDateField
        purchaseDateInput={draft.purchaseDateInput}
        purchaseDate={draft.purchaseDate}
        onChange={(updates) => onChange({ ...draft, ...updates })}
        testIdPrefix="item-cost-edit-purchase-date"
      />
      <AnnualUsageFrequencyField
        value={normalizeAnnualUsageFrequency(draft.annualUsageFrequency)}
        onChange={(annualUsageFrequency) => onChange({ ...draft, annualUsageFrequency })}
        testIdPrefix="item-cost-edit-annual-usage-frequency"
        control="slider"
      />
    </div>
  )
}

export default CostUsageSectionFormFields
