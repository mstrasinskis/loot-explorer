import type React from 'react';
import type { Item } from '../../../itemTypes';
import { normalizeItemCategory, type ItemCategory } from '../../../itemCategory';
import { CATEGORY_SELECT_OPTIONS_WITH_ICONS } from '../ItemCategoryChip';
import { SelectField } from '../../../components/fields/SelectField';
import { TextField } from '../../../components/fields/TextField';

export type BasicDraft = {
  name: string;
  description: string;
  category: ItemCategory;
  tags: string;
};

export const buildBasicDraft = (
  item: Pick<Item, 'name' | 'description' | 'tags' | 'category'>,
): BasicDraft => ({
  name: item.name,
  description: item.description ?? '',
  category: normalizeItemCategory(item.category),
  tags: item.tags.join(', '),
});

export const basicDraftToUpdates = (
  draft: BasicDraft,
): { name: string; description: string; category: ItemCategory; tags: string[] } => ({
  name: draft.name,
  description: draft.description.trim(),
  category: draft.category,
  tags: draft.tags
    .split(',')
    .map((t) => t.trim())
    .filter((t) => t !== ''),
});

type BasicSectionFormFieldsProps = {
  draft: BasicDraft;
  onChange: (draft: BasicDraft) => void;
  className?: string;
};

const BasicSectionFormFields: React.FC<BasicSectionFormFieldsProps> = ({
  draft,
  onChange,
  className,
}) => {
  return (
    <div className={className ?? 'flex flex-col gap-6'}>
      <TextField
        label="Item Name"
        type="text"
        required
        value={draft.name}
        onChange={(name) => onChange({ ...draft, name })}
        testId="item-basic-edit-name-input"
      />
      <TextField
        label="Description"
        value={draft.description}
        onChange={(description) => onChange({ ...draft, description })}
        testId="item-basic-edit-description-input"
        multiline
        rows={3}
      />
      <SelectField
        label="Category"
        value={draft.category}
        onChange={(category) => onChange({ ...draft, category })}
        options={CATEGORY_SELECT_OPTIONS_WITH_ICONS}
        testId="item-basic-edit-category-select"
      />
      <TextField
        label="Tags (comma separated)"
        type="text"
        value={draft.tags}
        onChange={(tags) => onChange({ ...draft, tags })}
        testId="item-basic-edit-tags-input"
      />
    </div>
  );
};

export default BasicSectionFormFields;
