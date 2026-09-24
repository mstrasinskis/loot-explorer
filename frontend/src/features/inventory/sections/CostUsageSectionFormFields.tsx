import type React from 'react';
import type { Item } from '../../../itemTypes';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import {
  normalizeAnnualUsageFrequency,
  type AnnualUsageFrequency,
} from '../../../annualUsageFrequency';
import {
  LEGACY_PURCHASE_DATE_INPUT,
  UNKNOWN_PURCHASE_DATE_VALUE,
  normalizePurchaseDateInput,
} from '../../../itemPurchaseDate';
import {
  deriveUsageFrequencyInput,
  normalizeUsageFrequencyInput,
  type UsageFrequencyInput,
} from '../../../usageFrequencyInput';
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils';
import PurchaseDateField from '../PurchaseDateField';
import AnnualUsageFrequencyField from '../AnnualUsageFrequencyField';
import PriceModeControl from '../PriceModeControl';

export type CostUsageDraft = {
  isPresent: boolean;
  purchasePrice: string;
  annualUpkeep: string;
  annualUsageFrequency: AnnualUsageFrequency;
  usageFrequencyInput: UsageFrequencyInput;
  purchaseDate: string;
  purchaseDateInput: ReturnType<typeof normalizePurchaseDateInput>;
};

export const buildCostUsageDraft = (item: Item): CostUsageDraft => {
  const isUnknown = item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE;
  return {
    isPresent: item.isPresent === true,
    purchasePrice: item.purchasePrice.toString(),
    annualUpkeep: item.annualUpkeep.toString(),
    annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
    usageFrequencyInput: deriveUsageFrequencyInput(item),
    purchaseDate: isUnknown ? '' : toDateInputValue(item.purchaseDate),
    purchaseDateInput: isUnknown
      ? 'unknown'
      : normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
  };
};

export const costUsageDraftToUpdates = (
  draft: CostUsageDraft,
): Pick<
  Item,
  | 'isPresent'
  | 'purchasePrice'
  | 'annualUpkeep'
  | 'annualUsageFrequency'
  | 'usageFrequencyInput'
  | 'purchaseDate'
  | 'purchaseDateInput'
> => ({
  isPresent: draft.isPresent,
  purchasePrice: draft.isPresent ? 0 : parseFloat(draft.purchasePrice) || 0,
  annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
  annualUsageFrequency: normalizeAnnualUsageFrequency(draft.annualUsageFrequency),
  usageFrequencyInput: normalizeUsageFrequencyInput(draft.usageFrequencyInput),
  purchaseDate:
    draft.purchaseDateInput === 'unknown'
      ? UNKNOWN_PURCHASE_DATE_VALUE
      : parseDateInputValue(draft.purchaseDate),
  purchaseDateInput: draft.purchaseDateInput,
});

type CostUsageSectionFormFieldsProps = {
  draft: CostUsageDraft;
  onChange: (draft: CostUsageDraft) => void;
  className?: string;
};

const CostUsageSectionFormFields: React.FC<CostUsageSectionFormFieldsProps> = ({
  draft,
  onChange,
  className,
}) => {
  return (
    <div className={className ?? 'flex flex-col gap-6'}>
      <PriceModeControl
        isPresent={draft.isPresent}
        purchasePrice={draft.purchasePrice}
        annualUpkeep={draft.annualUpkeep}
        onIsPresent={(isPresent) => onChange({ ...draft, isPresent })}
        onPurchasePrice={(purchasePrice) => onChange({ ...draft, purchasePrice })}
        onAnnualUpkeep={(annualUpkeep) => onChange({ ...draft, annualUpkeep })}
        priceTestId="item-cost-edit-price-input"
        upkeepTestId="item-cost-edit-annual-upkeep-input"
      />
      <PurchaseDateField
        purchaseDateInput={draft.purchaseDateInput}
        purchaseDate={draft.purchaseDate}
        onChange={(updates) => onChange({ ...draft, ...updates })}
        testIdPrefix="item-cost-edit-purchase-date"
      />
      <AnnualUsageFrequencyField
        annualUsageFrequency={normalizeAnnualUsageFrequency(draft.annualUsageFrequency)}
        usageFrequencyInput={draft.usageFrequencyInput}
        onChange={(updates) => onChange({ ...draft, ...updates })}
        testIdPrefix="item-cost-edit-annual-usage-frequency"
      />
    </div>
  );
};

export default CostUsageSectionFormFields;
