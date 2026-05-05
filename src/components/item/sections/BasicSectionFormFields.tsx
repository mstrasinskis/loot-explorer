import React from 'react'
import type { Item } from '../../../db'
import { TextField } from '../../fields/TextField'

export type BasicDraft = {
  name: string
  description: string
  tags: string
}

export const buildBasicDraft = (item: Pick<Item, 'name' | 'description' | 'tags'>): BasicDraft => ({
  name: item.name,
  description: item.description ?? '',
  tags: item.tags.join(', '),
})

export const basicDraftToUpdates = (draft: BasicDraft): { name: string; description: string; tags: string[] } => ({
  name: draft.name,
  description: draft.description.trim(),
  tags: draft.tags.split(',').map((t) => t.trim()).filter((t) => t !== ''),
})

type BasicSectionFormFieldsProps = {
  draft: BasicDraft
  onChange: (draft: BasicDraft) => void
  className?: string
}

const BasicSectionFormFields: React.FC<BasicSectionFormFieldsProps> = ({ draft, onChange, className }) => {
  return (
    <div className={className ?? 'space-y-4'}>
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
      <TextField
        label="Tags (comma separated)"
        type="text"
        value={draft.tags}
        onChange={(tags) => onChange({ ...draft, tags })}
        testId="item-basic-edit-tags-input"
      />
    </div>
  )
}

export default BasicSectionFormFields
