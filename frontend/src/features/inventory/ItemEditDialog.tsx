import React from 'react';
import { PlusIcon, XMarkIcon } from '@heroicons/react/24/outline';
import type { LucideIcon } from 'lucide-react';
import { SelectField, type SelectOption } from '../../components/fields/SelectField';
import { TextField } from '../../components/fields/TextField';
import ContentSection from '../../components/app/ContentSection';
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
import { MAX_ITEM_NOTES } from '../../item/itemNote';
import ColorDotSelector from './ColorDotSelector';
import DaysBetweenUsesField from './DaysBetweenUsesField';
import { CATEGORY_ICONS } from './ItemCategoryChip';
import PriceModeControl from './PriceModeControl';
import PurchaseDateField from './PurchaseDateField';
import {
  applyItemDraft,
  buildItemDraft,
  type EditableItemFields,
  type ItemDraft,
  type NoteDraft,
  newNoteDraft,
} from './itemDraft';

// An option of the category select: the icon, then the label.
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

type ItemEditFormProps = {
  item: EditableItemFields;
  onSave: (fields: EditableItemFields) => Promise<void>;
  onClose: () => void;
};

const ItemEditForm: React.FC<ItemEditFormProps> = ({ item, onSave, onClose }) => {
  const { dialogNode, showAlert } = useAppDialog();
  // Built once: the draft's note rows get their keys when it is built.
  const [initialDraft] = React.useState(() => buildItemDraft(item));
  const [draft, setDraft] = React.useState(initialDraft);
  const [isSaving, setIsSaving] = React.useState(false);
  const update = (changes: Partial<ItemDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));
  const updateNotes = (change: (notes: NoteDraft[]) => NoteDraft[]) =>
    setDraft((current) => ({ ...current, notes: change(current.notes) }));

  const isNameBlank = draft.name.trim() === '';
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);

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
          <ContentSection as="h3" title="Basic" className="gap-4">
            <TextField
              label="Item Name"
              required
              value={draft.name}
              onChange={(name) => update({ name })}
              invalid={isNameBlank}
              errorMessage="Name is required"
              testId="item-edit-name-input"
            />
            <SelectField
              label="Category"
              value={draft.category}
              onChange={(category) => update({ category })}
              options={CATEGORY_OPTIONS}
              testId="item-edit-category-select"
            />
          </ContentSection>

          <ContentSection as="h3" title="Notes">
            {draft.notes.map((note, index) => (
              <div key={note.key} className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <TextField
                    ariaLabel={`Note ${index + 1}`}
                    multiline
                    rows={2}
                    value={note.text}
                    onChange={(text) =>
                      updateNotes((notes) =>
                        notes.map((current) =>
                          current.key === note.key ? { ...current, text } : current,
                        ),
                      )
                    }
                    testId={`item-edit-note-input-${index + 1}`}
                  />
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove note ${index + 1}`}
                  onClick={() =>
                    updateNotes((notes) => notes.filter((current) => current.key !== note.key))
                  }
                  data-test-id={`item-edit-note-remove-button-${index + 1}`}
                >
                  <XMarkIcon className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              disabled={draft.notes.length >= MAX_ITEM_NOTES}
              onClick={() => updateNotes((notes) => [...notes, newNoteDraft()])}
              data-test-id="item-edit-note-add-button"
            >
              <PlusIcon className="h-3.5 w-3.5" aria-hidden="true" />
              Add note
            </Button>
          </ContentSection>

          <ContentSection as="h3" title="Cost & Usage" className="gap-4">
            <PriceModeControl
              purchasePrice={draft.purchasePrice}
              annualUpkeep={draft.annualUpkeep}
              onPurchasePrice={(purchasePrice) => update({ purchasePrice })}
              onAnnualUpkeep={(annualUpkeep) => update({ annualUpkeep })}
              testIdPrefix="item-edit-price"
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
          </ContentSection>

          <ContentSection as="h3" title="Physical" className="gap-4">
            <ColorDotSelector
              label="Colors"
              value={draft.colors}
              onChange={(colors) => update({ colors })}
              testIdPrefix="item-edit"
            />
          </ContentSection>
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
