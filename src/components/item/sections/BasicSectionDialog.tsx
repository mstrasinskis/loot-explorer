import React from 'react';
import type { Item } from '../../../db';
import { normalizeItemCategory, type ItemCategory } from '../../../itemCategory';
import { CATEGORY_SELECT_OPTIONS_WITH_ICONS } from '../ItemCategoryChip';
import { saveItemWithPhoto } from '../../../itemStore';
import { useAppDialog } from '../../../hooks/useAppDialog';
import { SelectField } from '../../fields/SelectField';
import { TextField } from '../../fields/TextField';
import { Button } from '../../ui/button';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';

type BasicSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item, photo: string) => Promise<void>;
};

type Draft = {
  name: string;
  description: string;
  category: ItemCategory;
  tags: string;
};

const buildDraft = (item: Item): Draft => ({
  name: item.name,
  description: item.description ?? '',
  category: normalizeItemCategory(item.category),
  tags: item.tags.join(', '),
});

const BasicSectionDialog: React.FC<BasicSectionDialogProps> = ({
  open,
  onClose,
  item,
  photo,
  onSave,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const [draft, setDraft] = React.useState<Draft>(() => buildDraft(item));
  const [isSaving, setIsSaving] = React.useState(false);
  const initialDraft = React.useMemo(() => buildDraft(item), [item]);
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);

  React.useEffect(() => {
    if (open) setDraft(buildDraft(item));
  }, [open, item]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setIsSaving(true);
      const updatedItem = {
        ...item,
        name: draft.name,
        description: draft.description.trim(),
        category: draft.category,
        tags: draft.tags
          .split(',')
          .map((t) => t.trim())
          .filter((t) => t !== ''),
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
        data-test-id="item-basic-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit basic info</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="flex flex-col gap-6 px-1 py-2">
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
              <SelectField
                label="Category"
                value={draft.category}
                onChange={(category) => setDraft((d) => ({ ...d, category }))}
                options={CATEGORY_SELECT_OPTIONS_WITH_ICONS}
                testId="item-basic-edit-category-select"
              />
              <TextField
                label="Tags (comma separated)"
                type="text"
                value={draft.tags}
                onChange={(tags) => setDraft((d) => ({ ...d, tags }))}
                testId="item-basic-edit-tags-input"
              />
            </div>
          </div>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button
              type="submit"
              data-test-id="item-basic-edit-save-button"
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

export default BasicSectionDialog;
