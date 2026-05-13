import React from 'react';
import type { Item } from '../../../db';
import { saveItemWithPhoto } from '../../../itemStore';
import { useAppDialog } from '../../../hooks/useAppDialog';
import { Button } from '../../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../../components/ui/dialog';
import PhysicalSectionFormFields, {
  buildPhysicalDraft,
  physicalDraftToUpdates,
  type PhysicalDraft,
} from './PhysicalSectionFormFields';

type PhysicalSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item, photo: string) => Promise<void>;
};

const PhysicalSectionDialog: React.FC<PhysicalSectionDialogProps> = ({
  open,
  onClose,
  item,
  photo,
  onSave,
}) => {
  const { dialogNode, showAlert } = useAppDialog();
  const [draft, setDraft] = React.useState<PhysicalDraft>(() => buildPhysicalDraft(item));
  const [isSaving, setIsSaving] = React.useState(false);
  const initialDraft = React.useMemo(() => buildPhysicalDraft(item), [item]);
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);

  React.useEffect(() => {
    if (open) setDraft(buildPhysicalDraft(item));
  }, [open, item]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setIsSaving(true);
      const updates = physicalDraftToUpdates(draft);
      const updatedItem: Item = { ...item, ...updates };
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
        data-test-id="item-physical-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit physical attributes</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="px-1 py-2">
              <PhysicalSectionFormFields draft={draft} onChange={setDraft} />
            </div>
          </div>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button
              type="submit"
              data-test-id="item-physical-edit-save-button"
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

export default PhysicalSectionDialog;
