import React from 'react';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import type { Item } from '../../../itemTypes';
import { normalizeItemCategory, type ItemCategory } from '../../../itemCategory';
import { CATEGORY_SELECT_OPTIONS_WITH_ICONS } from '../ItemCategoryChip';
import { useSaveItemWithPhoto } from '../../../itemQueries';
import { useAppDialog } from '../../../hooks/useAppDialog';
import { SelectField } from '../../../components/fields/SelectField';
import { TextField } from '../../../components/fields/TextField';
import { Button } from '../../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../../components/ui/dialog';

const basicSectionSchema = z.object({
  name: z.string().min(1, 'Name is required'),
  description: z.string(),
  category: z.custom<ItemCategory>(),
});

type BasicSectionFormValues = z.infer<typeof basicSectionSchema>;

const buildDefaultValues = (item: Item): BasicSectionFormValues => ({
  name: item.name,
  description: item.description ?? '',
  category: normalizeItemCategory(item.category),
});

type BasicSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item, photo: string) => Promise<void>;
};

const BasicSectionDialog: React.FC<BasicSectionDialogProps> = ({
  open,
  onClose,
  item,
  photo,
  onSave,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();

  const form = useForm<BasicSectionFormValues>({
    resolver: zodResolver(basicSectionSchema),
    defaultValues: buildDefaultValues(item),
  });

  React.useEffect(() => {
    if (open) form.reset(buildDefaultValues(item));
  }, [open, item, form.reset]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updatedItem: Item = {
        ...item,
        name: values.name,
        description: values.description.trim(),
        category: values.category,
      };
      await (onSave ? onSave(updatedItem, photo) : saveItem({ item: updatedItem, photo }));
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
        data-test-id="item-basic-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit basic info</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="flex flex-col gap-6 px-1 py-2">
              <Controller
                control={form.control}
                name="name"
                render={({ field, fieldState }) => (
                  <TextField
                    label="Item Name"
                    type="text"
                    required
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    onBlur={field.onBlur}
                    invalid={!!fieldState.error}
                    errorMessage={fieldState.error?.message}
                    testId="item-basic-edit-name-input"
                  />
                )}
              />
              <Controller
                control={form.control}
                name="description"
                render={({ field }) => (
                  <TextField
                    label="Description"
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    onBlur={field.onBlur}
                    testId="item-basic-edit-description-input"
                    multiline
                    rows={4}
                  />
                )}
              />
              <Controller
                control={form.control}
                name="category"
                render={({ field }) => (
                  <SelectField
                    label="Category"
                    value={field.value}
                    onChange={(v) => field.onChange(v)}
                    options={CATEGORY_SELECT_OPTIONS_WITH_ICONS}
                    testId="item-basic-edit-category-select"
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
              data-test-id="item-basic-edit-save-button"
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

export default BasicSectionDialog;
