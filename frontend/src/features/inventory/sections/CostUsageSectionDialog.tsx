import React from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import type { Item } from '../../../itemTypes';
import { useSaveItemWithPhoto } from '../../../itemQueries';
import { useAppDialog } from '../../../hooks/useAppDialog';
import type { AnnualUsageFrequency } from '../../../annualUsageFrequency';
import type { UsageFrequencyInput } from '../../../usageFrequencyInput';
import type { PurchaseDateInput } from '../../../itemPurchaseDate';
import { Button } from '../../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../../components/ui/dialog';
import PriceModeControl from '../PriceModeControl';
import PurchaseDateField from '../PurchaseDateField';
import AnnualUsageFrequencyField from '../AnnualUsageFrequencyField';
import {
  buildCostUsageDraft,
  costUsageDraftToUpdates,
  type CostUsageDraft,
} from './CostUsageSectionFormFields';

const costUsageSectionSchema = z.object({
  isPresent: z.boolean(),
  purchasePrice: z.string(),
  annualUpkeep: z.string(),
  annualUsageFrequency: z.custom<AnnualUsageFrequency>(),
  usageFrequencyInput: z.custom<UsageFrequencyInput>(),
  purchaseDate: z.string(),
  purchaseDateInput: z.custom<PurchaseDateInput>(),
});

type CostUsageSectionFormValues = z.infer<typeof costUsageSectionSchema>;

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
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();

  const form = useForm<CostUsageSectionFormValues>({
    resolver: zodResolver(costUsageSectionSchema),
    defaultValues: buildCostUsageDraft(item),
  });

  React.useEffect(() => {
    if (open) form.reset(buildCostUsageDraft(item));
  }, [open, item, form.reset]);

  const { watch, setValue } = form;
  const { isSubmitting, isDirty } = form.formState;

  const isPresent = watch('isPresent');
  const purchasePrice = watch('purchasePrice');
  const annualUpkeep = watch('annualUpkeep');
  const purchaseDateInput = watch('purchaseDateInput');
  const purchaseDate = watch('purchaseDate');
  const annualUsageFrequency = watch('annualUsageFrequency');
  const usageFrequencyInput = watch('usageFrequencyInput');

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updates = costUsageDraftToUpdates(values as CostUsageDraft);
      await (onSave
        ? onSave({ ...item, ...updates }, photo)
        : saveItem({ item: { ...item, ...updates }, photo }));
      onClose();
    } catch (error) {
      console.error('Update error:', error);
      void showAlert({
        title: 'Update failed',
        message: 'The item could not be updated. Please try again.',
        variant: 'danger',
      });
    }
  });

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
        <form onSubmit={onSubmit}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="flex flex-col gap-6 px-1 py-2">
              <PriceModeControl
                isPresent={isPresent}
                purchasePrice={purchasePrice}
                annualUpkeep={annualUpkeep}
                onIsPresent={(v) => setValue('isPresent', v, { shouldDirty: true })}
                onPurchasePrice={(v) => setValue('purchasePrice', v, { shouldDirty: true })}
                onAnnualUpkeep={(v) => setValue('annualUpkeep', v, { shouldDirty: true })}
                priceTestId="item-cost-edit-price-input"
                upkeepTestId="item-cost-edit-annual-upkeep-input"
              />
              <PurchaseDateField
                purchaseDateInput={purchaseDateInput}
                purchaseDate={purchaseDate}
                onChange={({ purchaseDateInput: pdi, purchaseDate: pd }) => {
                  setValue('purchaseDateInput', pdi, { shouldDirty: true });
                  setValue('purchaseDate', pd, { shouldDirty: true });
                }}
                testIdPrefix="item-cost-edit-purchase-date"
              />
              <AnnualUsageFrequencyField
                annualUsageFrequency={annualUsageFrequency}
                usageFrequencyInput={usageFrequencyInput}
                onChange={({ annualUsageFrequency: auf, usageFrequencyInput: ufi }) => {
                  setValue('annualUsageFrequency', auf, { shouldDirty: true });
                  setValue('usageFrequencyInput', ufi, { shouldDirty: true });
                }}
                testIdPrefix="item-cost-edit-annual-usage-frequency"
              />
            </div>
          </div>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button
              type="submit"
              data-test-id="item-cost-edit-save-button"
              disabled={isSubmitting || !isDirty}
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
