import React from 'react';
import type { Item } from '../../../db';
import { isItemColor } from '../../../itemColor';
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

export type PhysicalDraft = {
  size: ItemSize;
  weight: string;
  color: ItemColor;
  material: ItemMaterial;
};

const isItemMaterial = (value: string): value is ItemMaterial =>
  (ITEM_MATERIALS as readonly string[]).includes(value);

const isItemSize = (value: string): value is ItemSize =>
  (ITEM_SIZES as readonly string[]).includes(value);

export const buildPhysicalDraft = (
  item: Pick<Item, 'size' | 'weight' | 'color' | 'material'>,
): PhysicalDraft => ({
  size: isItemSize(item.size) ? item.size : DEFAULT_ITEM_SIZE,
  weight: item.weight?.toString() ?? '',
  color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
  material: isItemMaterial(item.material) ? item.material : 'mixed',
});

export const physicalDraftToUpdates = (
  draft: PhysicalDraft,
): { size: ItemSize; weight: number | undefined; color: ItemColor; material: ItemMaterial } => ({
  size: draft.size,
  weight: parseFloat(draft.weight) || undefined,
  color: draft.color,
  material: draft.material,
});

type PhysicalSectionFormFieldsProps = {
  draft: PhysicalDraft;
  onChange: (draft: PhysicalDraft) => void;
  className?: string;
};

const PhysicalSectionFormFields: React.FC<PhysicalSectionFormFieldsProps> = ({
  draft,
  onChange,
  className,
}) => {
  return (
    <div className={className ?? 'flex flex-col gap-6'}>
      <div className="space-y-2">
        <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
          <RulerDimensionLine className="size-3.5 shrink-0" aria-hidden="true" />
          Size
        </span>
        <ItemSizeRadioGroup
          value={draft.size}
          onChange={(size) => onChange({ ...draft, size })}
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
        onChange={(weight) => onChange({ ...draft, weight })}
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
        onChange={(material) => onChange({ ...draft, material })}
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
        onChange={(color) => onChange({ ...draft, color })}
        testIdPrefix="item-physical-edit"
      />
    </div>
  );
};

export default PhysicalSectionFormFields;
