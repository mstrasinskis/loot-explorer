import React from 'react';
import type { Item } from '../../../db';
import { saveItemWithPhoto } from '../../../itemStore';
import { isItemColor } from '../../../itemColor';
import { useAppDialog } from '../../../hooks/useAppDialog';
import {
  DEFAULT_ITEM_COLOR,
  DEFAULT_ITEM_SIZE,
  ITEM_MATERIALS,
  ITEM_SIZES,
  type ItemColor,
  type ItemMaterial,
  type ItemSize,
} from '../itemFormSchema';
import { RulerDimensionLine, WeightTilde, Palette, Shapes } from 'lucide-react';
import ColorDotSelector from '../ColorDotSelector';
import ItemMaterialSelectField from '../ItemMaterialSelectField';
import ItemSizeRadioGroup from '../ItemSizeRadioGroup';
import { TextField } from '../../fields/TextField';
import { Button } from '../../ui/button';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';

type PhysicalSectionDialogProps = {
  open: boolean;
  onClose: () => void;
  item: Item;
  photo: string;
  onSave?: (item: Item, photo: string) => Promise<void>;
};

type Draft = {
  size: ItemSize;
  weight: string;
  color: ItemColor;
  material: ItemMaterial;
};

const isItemMaterial = (value: string): value is ItemMaterial =>
  (ITEM_MATERIALS as readonly string[]).includes(value);

const isItemSize = (value: string): value is ItemSize =>
  (ITEM_SIZES as readonly string[]).includes(value);

const buildDraft = (item: Item): Draft => ({
  size: isItemSize(item.size) ? item.size : DEFAULT_ITEM_SIZE,
  weight: item.weight?.toString() ?? '',
  color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
  material: isItemMaterial(item.material) ? item.material : 'mixed',
});

const PhysicalSectionDialog: React.FC<PhysicalSectionDialogProps> = ({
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
        size: draft.size,
        weight: parseFloat(draft.weight) || undefined,
        color: draft.color,
        material: draft.material,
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
        data-test-id="item-physical-edit-dialog"
        className="sm:max-w-lg"
      >
        <DialogHeader>
          <DialogTitle>Edit physical attributes</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSave}>
          <div className="max-h-[60vh] overflow-y-auto">
            <div className="flex flex-col gap-6 px-1 py-2">
              <div className="space-y-2">
                <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
                  <RulerDimensionLine className="size-3.5 shrink-0" aria-hidden="true" />
                  Size
                </span>
                <ItemSizeRadioGroup
                  value={draft.size}
                  onChange={(size) => setDraft((d) => ({ ...d, size }))}
                  testIdPrefix="item-physical-edit"
                />
              </div>
              <TextField
                label={
                  <span className="flex items-center gap-1.5">
                    <WeightTilde className="size-3.5 shrink-0" aria-hidden="true" />
                    Weight (kg)
                  </span>
                }
                type="number"
                step="0.01"
                value={draft.weight}
                onChange={(weight) => setDraft((d) => ({ ...d, weight }))}
                testId="item-physical-edit-weight-input"
              />
              <ItemMaterialSelectField
                label={
                  <span className="flex items-center gap-1.5">
                    <Shapes className="size-3.5 shrink-0" aria-hidden="true" />
                    Material
                  </span>
                }
                value={draft.material}
                onChange={(material) => setDraft((d) => ({ ...d, material }))}
                testId="item-physical-edit-material-select"
              />
              <ColorDotSelector
                label={
                  <span className="flex items-center gap-1.5">
                    <Palette className="size-3.5 shrink-0" aria-hidden="true" />
                    Color
                  </span>
                }
                value={draft.color}
                onChange={(color) => setDraft((d) => ({ ...d, color }))}
                testIdPrefix="item-physical-edit"
              />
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
