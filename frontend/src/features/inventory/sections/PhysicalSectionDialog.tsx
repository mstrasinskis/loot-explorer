import React from 'react';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import type { Item } from '../../../itemTypes';
import type { ItemColor } from '../../../itemColor';
import type { ItemOrientation } from '../../../itemOrientation';
import type { VolumeCompressibility } from '../../../itemVolumeEstimate';
import { useSaveItemWithPhoto } from '../../../itemQueries';
import { useAppDialog } from '../../../hooks/useAppDialog';
import { TextField } from '../../../components/fields/TextField';
import { Button } from '../../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../../components/ui/dialog';
import ColorDotSelector from '../ColorDotSelector';
import ItemMaterialSelectField from '../ItemMaterialSelectField';
import { BoxIcon, WeightTilde, Palette, Shapes } from 'lucide-react';
import type { ItemMaterial } from '../itemFormSchema';
import { buildPhysicalDraft, physicalDraftToUpdates } from './PhysicalSectionFormFields';

const physicalSectionSchema = z.object({
  weight: z.string(),
  color: z.custom<ItemColor>(),
  material: z.custom<ItemMaterial>(),
  dimensionWidth: z.string(),
  dimensionHeight: z.string(),
  dimensionDepth: z.string(),
  compressibility: z.custom<VolumeCompressibility | ''>(),
  volumeConfidence: z.number(),
  orientation: z.custom<ItemOrientation>(),
});

type PhysicalSectionFormValues = z.infer<typeof physicalSectionSchema>;

type PhysicalSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item & ReturnType<typeof physicalDraftToUpdates>, photo: string) => Promise<void>;
};

const PhysicalSectionDialog: React.FC<PhysicalSectionDialogProps> = ({
  open,
  onClose,
  item,
  photo,
  onSave,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();

  const form = useForm<PhysicalSectionFormValues>({
    resolver: zodResolver(physicalSectionSchema),
    defaultValues: buildPhysicalDraft(item),
  });

  React.useEffect(() => {
    if (open) form.reset(buildPhysicalDraft(item));
  }, [open, item, form.reset]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updates = physicalDraftToUpdates(values);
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

  const { isSubmitting, isDirty } = form.formState;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
    >
      <DialogContent
        aria-describedby={undefined}
        data-test-id="item-physical-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit physical attributes</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="flex flex-col gap-6 px-1 py-2">
              <div className="space-y-3">
                <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
                  <BoxIcon className="size-3.5 shrink-0" aria-hidden="true" />
                  Dimensions & Volume
                </span>
                <div className="grid grid-cols-3 gap-2">
                  <Controller
                    control={form.control}
                    name="dimensionWidth"
                    render={({ field, fieldState }) => (
                      <TextField
                        label="Width (cm)"
                        type="number"
                        step="0.1"
                        value={field.value}
                        onChange={(v) => field.onChange(v)}
                        onBlur={field.onBlur}
                        invalid={!!fieldState.error}
                        errorMessage={fieldState.error?.message}
                        testId="item-physical-edit-dimension-width"
                      />
                    )}
                  />
                  <Controller
                    control={form.control}
                    name="dimensionHeight"
                    render={({ field, fieldState }) => (
                      <TextField
                        label="Height (cm)"
                        type="number"
                        step="0.1"
                        value={field.value}
                        onChange={(v) => field.onChange(v)}
                        onBlur={field.onBlur}
                        invalid={!!fieldState.error}
                        errorMessage={fieldState.error?.message}
                        testId="item-physical-edit-dimension-height"
                      />
                    )}
                  />
                  <Controller
                    control={form.control}
                    name="dimensionDepth"
                    render={({ field, fieldState }) => (
                      <TextField
                        label="Depth (cm)"
                        type="number"
                        step="0.1"
                        value={field.value}
                        onChange={(v) => field.onChange(v)}
                        onBlur={field.onBlur}
                        invalid={!!fieldState.error}
                        errorMessage={fieldState.error?.message}
                        testId="item-physical-edit-dimension-depth"
                      />
                    )}
                  />
                </div>
              </div>

              <Controller
                control={form.control}
                name="weight"
                render={({ field, fieldState }) => (
                  <TextField
                    label={
                      <span className="flex items-center gap-1.5">
                        <WeightTilde className="size-3.5 shrink-0" aria-hidden="true" />
                        Weight (kg)
                      </span>
                    }
                    type="number"
                    step="0.01"
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    onBlur={field.onBlur}
                    invalid={!!fieldState.error}
                    errorMessage={fieldState.error?.message}
                    testId="item-physical-edit-weight-input"
                  />
                )}
              />

              <Controller
                control={form.control}
                name="material"
                render={({ field }) => (
                  <ItemMaterialSelectField
                    label={
                      <span className="flex items-center gap-1.5">
                        <Shapes className="size-3.5 shrink-0" aria-hidden="true" />
                        Material
                      </span>
                    }
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    testId="item-physical-edit-material-select"
                  />
                )}
              />

              <Controller
                control={form.control}
                name="color"
                render={({ field }) => (
                  <ColorDotSelector
                    label={
                      <span className="flex items-center gap-1.5">
                        <Palette className="size-3.5 shrink-0" aria-hidden="true" />
                        Color
                      </span>
                    }
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    testIdPrefix="item-physical-edit"
                  />
                )}
              />
            </div>
          </div>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button
              type="submit"
              data-test-id="item-physical-edit-save-button"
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

export default PhysicalSectionDialog;
