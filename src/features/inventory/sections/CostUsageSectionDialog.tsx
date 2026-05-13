import React from 'react';
import type { Item } from '../../../db';
import { saveItemWithPhoto } from '../../../itemStore';
import { useAppDialog } from '../../../hooks/useAppDialog';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../../itemPurchaseDate';
import { parseDateInputValue } from '../../../utils/dateInputUtils';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import { normalizeAnnualUsageFrequency } from '../../../annualUsageFrequency';
import { normalizeUsageFrequencyInput } from '../../../usageFrequencyInput';
import { Button } from '../../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../../components/ui/dialog';
import CostUsageSectionFormFields, {
  buildCostUsageDraft,
  type CostUsageDraft,
} from './CostUsageSectionFormFields';

type CostUsageSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item, photo: string) => Promise<void>;
};

const CostUsageSectionDialog: React.FC<CostUsageSectionDialogProps> = ({
  open,
  onClose,
  item,
  photo,
  onSave,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const [draft, setDraft] = React.useState<CostUsageDraft>(() => buildCostUsageDraft(item));
  const [isSaving, setIsSaving] = React.useState(false);
  const initialDraft = React.useMemo(() => buildCostUsageDraft(item), [item]);
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);

  React.useEffect(() => {
    if (open) setDraft(buildCostUsageDraft(item));
  }, [open, item]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setIsSaving(true);
      const updatedItem: Item = {
        ...item,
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
      };
      await (onSave ? onSave(updatedItem, photo) : saveItemWithPhoto(updatedItem, photo));
      onClose();
    } catch (error) {
      console.error('Update error:', error);
      void showAlert({
        title: 'Update failed',
        message: 'The item could not be updated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
    >
      <DialogContent
        aria-describedby={undefined}
        data-test-id="item-cost-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit cost & usage</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="px-1 py-2">
              <CostUsageSectionFormFields draft={draft} onChange={setDraft} />
            </div>
          </div>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button
              type="submit"
              data-test-id="item-cost-edit-save-button"
              disabled={isSaving || !hasChanges}
            >
              Save
            </Button>
          </DialogFooter>
        </form>
        {dialogNode}
      </DialogContent>
    </Dialog>
  );
};

export default CostUsageSectionDialog;
