import React from 'react';
import type { LucideIcon } from 'lucide-react';
import { SelectField, type SelectOption } from '../../components/fields/SelectField';
import { TextField } from '../../components/fields/TextField';
import { TextListField } from '../../components/fields/TextListField';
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
import { parseDateInputValue } from '../../utils/dateInputUtils';
import { ITEM_CATEGORIES, ITEM_CATEGORY_LABELS } from '../../item/itemCategory';
import { newFunctionDraft } from '../../item/functionDraft';
import { MAX_ITEM_FUNCTIONS } from '../../item/itemFunction';
import { isItemQuantityInput, MAX_ITEM_QUANTITY } from '../../item/itemQuantity';
import { MAX_ITEM_NOTES } from '../../item/note';
import { newNoteDraft } from '../../item/noteDraft';
import ColorDotSelector from './ColorDotSelector';
import DaysBetweenUsesField from './DaysBetweenUsesField';
import { CATEGORY_ICONS } from './categoryIcons';
import PriceModeControl from './PriceModeControl';
import PurchaseDateField from './PurchaseDateField';
import {
  applyItemDraft,
  buildItemDraft,
  type EditableItemFields,
  type ItemDraft,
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
  /** Where the form puts its answer to a dismissal of the dialog, which knows no draft. */
  dismissRef: React.RefObject<() => void>;
};

const ItemEditForm: React.FC<ItemEditFormProps> = ({ item, onSave, onClose, dismissRef }) => {
  const { dialogNode, isDialogOpen, cancelDialog, showAlert, showConfirm } = useAppDialog();
  // Built once: the draft's note rows get their keys when it is built.
  const [initialDraft] = React.useState(() => buildItemDraft(item));
  const [draft, setDraft] = React.useState(initialDraft);
  const [isSaving, setIsSaving] = React.useState(false);
  const update = (changes: Partial<ItemDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));

  const isNameBlank = draft.name.trim() === '';
  const isQuantityInvalid = !isItemQuantityInput(draft.quantity);
  // A cleared date input, the one way the field leaves the item without a date
  const isDateMissing = Number.isNaN(parseDateInputValue(draft.purchaseDate));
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

  // Escape, a click beside the dialog and its close button are easy to hit by accident, so they
  // ask before they drop changes. *Cancel* says what it does and asks nothing.
  const dismiss = async () => {
    // While a save runs there is no way out, as *Cancel* is disabled.
    if (isSaving) return;
    // Escape or a click beside the question answers it no. Radix hands them to the question a
    // render after it shows, and the editor takes them until then, so the editor answers too.
    if (isDialogOpen) {
      cancelDialog();
      return;
    }
    if (hasChanges) {
      const shouldDiscard = await showConfirm({
        title: 'Discard changes?',
        message: 'Your changes to this item will be lost.',
        confirmLabel: 'Discard',
        cancelLabel: 'Keep editing',
      });
      if (!shouldDiscard) return;
    }
    onClose();
  };
  React.useEffect(() => {
    dismissRef.current = () => void dismiss();
  });

  return (
    <form onSubmit={handleSubmit} className="flex min-h-0 flex-col gap-6">
      {/* The fields scroll, between the title and the actions. */}
      <div className="-mx-6 min-h-0 overflow-y-auto px-6">
        <div className="flex flex-col gap-8 py-1">
          <ContentSection as="h3" title="Basic" className="gap-4">
            <TextField
              label="Name"
              required
              value={draft.name}
              onChange={(name) => update({ name })}
              invalid={isNameBlank}
              errorMessage="Name is required"
              testId="item-edit-name-input"
            />
            <SelectField
              name="category"
              label="Category"
              value={draft.category}
              onChange={(category) => update({ category })}
              options={CATEGORY_OPTIONS}
              testId="item-edit-category-select"
            />
            <TextField
              label="Quantity"
              type="number"
              inputMode="numeric"
              min={1}
              max={MAX_ITEM_QUANTITY}
              step={1}
              value={draft.quantity}
              onChange={(quantity) => update({ quantity })}
              description={
                Number(draft.quantity) > 1 ? 'The price, upkeep and use are of one.' : undefined
              }
              invalid={isQuantityInvalid}
              errorMessage={`A whole number from 1 to ${MAX_ITEM_QUANTITY}`}
              className="w-28"
              testId="item-edit-quantity-input"
            />
          </ContentSection>

          <ContentSection as="h3" title="Notes">
            <TextListField
              value={draft.notes}
              onChange={(notes) => update({ notes })}
              newRow={newNoteDraft}
              max={MAX_ITEM_NOTES}
              rowLabel="Note"
              testIdPrefix="item-edit-note"
            />
          </ContentSection>

          <ContentSection as="h3" title="Functions">
            <TextListField
              value={draft.functions}
              onChange={(functions) => update({ functions })}
              newRow={newFunctionDraft}
              max={MAX_ITEM_FUNCTIONS}
              rowLabel="Function"
              testIdPrefix="item-edit-function"
            />
          </ContentSection>

          <ContentSection as="h3" title="Cost & usage" className="gap-4">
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
      <DialogFooter>
        <Button
          type="button"
          variant="ghost"
          onClick={onClose}
          disabled={isSaving}
          data-test-id="item-edit-cancel-button"
        >
          Cancel
        </Button>
        <Button
          type="submit"
          data-test-id="item-edit-save-button"
          disabled={isSaving || isNameBlank || isQuantityInvalid || isDateMissing || !hasChanges}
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

/**
 * The one editor of an item's fields, opened by the item page and the capture cards. Dismissed with
 * changes in it, by Escape, a click beside it or its close button, it asks before it drops them.
 */
const ItemEditDialog: React.FC<ItemEditDialogProps> = ({ open, onClose, item, onSave }) => {
  const dismissRef = React.useRef<() => void>(onClose);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) dismissRef.current();
      }}
    >
      <DialogContent
        aria-describedby={undefined}
        data-test-id="item-edit-dialog"
        className="flex max-h-11/12 flex-col"
      >
        <DialogHeader>
          {/* Clear of the close button in the corner. */}
          <DialogTitle className="pr-10">Edit item</DialogTitle>
        </DialogHeader>
        {/* The dialog mounts its content when it opens, so the form starts from the item each time. */}
        <ItemEditForm item={item} onSave={onSave} onClose={onClose} dismissRef={dismissRef} />
      </DialogContent>
    </Dialog>
  );
};

export default ItemEditDialog;
