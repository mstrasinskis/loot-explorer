import React from 'react';
import type { LucideIcon } from 'lucide-react';
import { SelectField, type SelectOption } from '../../components/fields/SelectField';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../components/ui/dialog';
import { useAppDialog } from '../../hooks/useAppDialog';
import { ITEM_CATEGORIES, ITEM_CATEGORY_LABELS } from '../../item/itemCategory';
import { ITEM_MATERIAL_LABELS, ITEM_MATERIALS } from '../../item/itemMaterial';
import ColorDotSelector from './ColorDotSelector';
import DaysBetweenUsesField from './DaysBetweenUsesField';
import { CATEGORY_ICONS } from './ItemCategoryChip';
import { MATERIAL_ICONS } from './ItemMaterialIcon';
import PriceModeControl from './PriceModeControl';
import PurchaseDateField from './PurchaseDateField';
import {
  applyItemDraft,
  buildItemDraft,
  type EditableItemFields,
  type ItemDraft,
} from './itemDraft';

// An option of the category and material selects: the icon, then the label.
const iconOption = <TValue extends string>(
  value: TValue,
  Icon: LucideIcon,
  label: string,
): SelectOption<TValue> => ({
  value,
  label: (
    <span className="flex items-center gap-2">
      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      {label}
    </span>
  ),
});

const CATEGORY_OPTIONS = ITEM_CATEGORIES.map((category) =>
  iconOption(category, CATEGORY_ICONS[category], ITEM_CATEGORY_LABELS[category]),
);

const MATERIAL_OPTIONS = ITEM_MATERIALS.map((material) =>
  iconOption(material, MATERIAL_ICONS[material], ITEM_MATERIAL_LABELS[material]),
);

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <section className="flex flex-col gap-4">
    <h3 className="theme-subtle-text text-xs font-black uppercase tracking-widest">{title}</h3>
    {children}
  </section>
);

type ItemEditFormProps = {
  item: EditableItemFields;
  onSave: (fields: EditableItemFields) => Promise<void>;
  onClose: () => void;
};

const ItemEditForm: React.FC<ItemEditFormProps> = ({ item, onSave, onClose }) => {
  const { dialogNode, showAlert } = useAppDialog();
  const [draft, setDraft] = React.useState(() => buildItemDraft(item));
  const [isSaving, setIsSaving] = React.useState(false);
  const update = (changes: Partial<ItemDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));

  const isNameBlank = draft.name.trim() === '';
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(buildItemDraft(item));

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSaving(true);
    try {
      await onSave(applyItemDraft(draft));
    } catch (error) {
      console.error('Update error:', error);
      void showAlert({
        title: 'Update failed',
        message: 'The item could not be updated. Please try again.',
        variant: 'danger',
      });
      setIsSaving(false);
      return;
    }
    onClose();
  };

  return (
    <form onSubmit={handleSubmit}>
      <div className="max-h-[60vh] overflow-y-auto">
        <div className="flex flex-col gap-8 px-1 py-2">
          <Section title="Basic">
            <TextField
              label="Item Name"
              required
              value={draft.name}
              onChange={(name) => update({ name })}
              invalid={isNameBlank}
              errorMessage="Name is required"
              testId="item-edit-name-input"
            />
            <TextField
              label="Description"
              multiline
              rows={4}
              value={draft.description}
              onChange={(description) => update({ description })}
              testId="item-edit-description-input"
            />
            <SelectField
              label="Category"
              value={draft.category}
              onChange={(category) => update({ category })}
              options={CATEGORY_OPTIONS}
              testId="item-edit-category-select"
            />
          </Section>

          <Section title="Cost & Usage">
            <PriceModeControl
              purchasePrice={draft.purchasePrice}
              annualUpkeep={draft.annualUpkeep}
              onPurchasePrice={(purchasePrice) => update({ purchasePrice })}
              onAnnualUpkeep={(annualUpkeep) => update({ annualUpkeep })}
              priceTestId="item-edit-price-input"
              upkeepTestId="item-edit-annual-upkeep-input"
            />
            <PurchaseDateField
              value={draft.purchaseDate}
              onChange={(purchaseDate) => update({ purchaseDate })}
              testIdPrefix="item-edit-purchase-date"
            />
            <DaysBetweenUsesField
              value={draft.daysBetweenUses}
              onChange={(daysBetweenUses) => update({ daysBetweenUses })}
              testIdPrefix="item-edit-days-between-uses"
            />
          </Section>

          <Section title="Physical">
            <div className="grid grid-cols-3 gap-2">
              <TextField
                label="Width (cm)"
                type="number"
                min={0}
                step="0.1"
                value={draft.width}
                onChange={(width) => update({ width })}
                testId="item-edit-width-input"
              />
              <TextField
                label="Height (cm)"
                type="number"
                min={0}
                step="0.1"
                value={draft.height}
                onChange={(height) => update({ height })}
                testId="item-edit-height-input"
              />
              <TextField
                label="Depth (cm)"
                type="number"
                min={0}
                step="0.1"
                value={draft.depth}
                onChange={(depth) => update({ depth })}
                testId="item-edit-depth-input"
              />
            </div>
            <TextField
              label="Weight (kg)"
              type="number"
              min={0}
              step="0.01"
              value={draft.weight}
              onChange={(weight) => update({ weight })}
              testId="item-edit-weight-input"
            />
            <SelectField
              label="Material"
              value={draft.material}
              onChange={(material) => update({ material })}
              options={MATERIAL_OPTIONS}
              testId="item-edit-material-select"
            />
            <ColorDotSelector
              label="Color"
              value={draft.color}
              onChange={(color) => update({ color })}
              testIdPrefix="item-edit"
            />
          </Section>
        </div>
      </div>
      <DialogFooter className="mt-4">
        <Button
          type="button"
          variant="outline"
          onClick={onClose}
          disabled={isSaving}
          data-test-id="item-edit-cancel-button"
        >
          Cancel
        </Button>
        <Button
          type="submit"
          data-test-id="item-edit-save-button"
          disabled={isSaving || isNameBlank || !hasChanges}
        >
          Save
        </Button>
      </DialogFooter>
      {dialogNode}
    </form>
  );
};

type ItemEditDialogProps = {
  open: boolean;
  onClose: () => void;
  item: EditableItemFields;
  /** Stores the edited fields. When it throws, the dialog shows an alert and stays open. */
  onSave: (fields: EditableItemFields) => Promise<void>;
};

/** The one editor of an item's fields, opened by the item page and the capture cards. */
const ItemEditDialog: React.FC<ItemEditDialogProps> = ({ open, onClose, item, onSave }) => (
  <Dialog
    open={open}
    onOpenChange={(next) => {
      if (!next) onClose();
    }}
  >
    <DialogContent
      aria-describedby={undefined}
      data-test-id="item-edit-dialog"
      className="sm:max-w-lg"
    >
      <DialogHeader>
        <DialogTitle>Edit item</DialogTitle>
      </DialogHeader>
      {/* The dialog mounts its content when it opens, so the form starts from the item each time. */}
      <ItemEditForm item={item} onSave={onSave} onClose={onClose} />
    </DialogContent>
  </Dialog>
);

export default ItemEditDialog;
