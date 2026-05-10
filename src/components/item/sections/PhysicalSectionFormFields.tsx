import type React from 'react';
import type { Item } from '../../../db';
import { isItemColor } from '../../../itemColor';
import {
  ITEM_ORIENTATION_OPTIONS,
  normalizeItemOrientation,
  type ItemOrientation,
} from '../../../itemOrientation';
import {
  DEFAULT_ITEM_COLOR,
  DEFAULT_ITEM_SIZE,
  ITEM_MATERIALS,
  ITEM_SIZES,
  type ItemColor,
  type ItemMaterial,
  type ItemSize,
} from '../itemFormSchema';
import {
  VOLUME_COMPRESSIBILITY_OPTIONS,
  normalizeItemVolumeEstimate,
  type ItemVolumeEstimate,
  type VolumeCompressibility,
} from '../../../itemVolumeEstimate';
import { BoxIcon, RulerDimensionLine, WeightTilde, Palette, Shapes } from 'lucide-react';
import ColorDotSelector from '../ColorDotSelector';
import ItemMaterialSelectField from '../ItemMaterialSelectField';
import ItemSizeRadioGroup from '../ItemSizeRadioGroup';
import { TextField } from '../../fields/TextField';
import { SelectField } from '../../fields/SelectField';

export type PhysicalDraft = {
  size: ItemSize;
  weight: string;
  color: ItemColor;
  material: ItemMaterial;
  dimensionWidth: string;
  dimensionHeight: string;
  dimensionDepth: string;
  compressibility: VolumeCompressibility | '';
  volumeConfidence: number;
  orientation: ItemOrientation;
};

const isItemMaterial = (value: string): value is ItemMaterial =>
  (ITEM_MATERIALS as readonly string[]).includes(value);

const isItemSize = (value: string): value is ItemSize =>
  (ITEM_SIZES as readonly string[]).includes(value);

export const buildPhysicalDraft = (
  item: Pick<Item, 'size' | 'weight' | 'color' | 'material' | 'volumeEstimate' | 'orientation'>,
): PhysicalDraft => {
  const ve = item.volumeEstimate;
  return {
    size: isItemSize(item.size) ? item.size : DEFAULT_ITEM_SIZE,
    weight: item.weight?.toString() ?? '',
    color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
    material: isItemMaterial(item.material) ? item.material : 'mixed',
    dimensionWidth: ve?.dimensionsCm.width.toString() ?? '',
    dimensionHeight: ve?.dimensionsCm.height.toString() ?? '',
    dimensionDepth: ve?.dimensionsCm.depth.toString() ?? '',
    compressibility: ve?.compressibility ?? '',
    volumeConfidence: ve?.confidence ?? 0.5,
    orientation: normalizeItemOrientation(item.orientation) ?? 'neutral',
  };
};

export const physicalDraftToUpdates = (
  draft: PhysicalDraft,
): {
  size: ItemSize;
  weight: number | undefined;
  color: ItemColor;
  material: ItemMaterial;
  volumeEstimate: ItemVolumeEstimate | undefined;
  orientation: ItemOrientation | undefined;
} => {
  const width = parseFloat(draft.dimensionWidth);
  const height = parseFloat(draft.dimensionHeight);
  const depth = parseFloat(draft.dimensionDepth);
  const hasValidDimensions = width > 0 && height > 0 && depth > 0 && draft.compressibility !== '';

  let volumeEstimate: ItemVolumeEstimate | undefined;
  if (hasValidDimensions) {
    volumeEstimate = normalizeItemVolumeEstimate({
      dimensionsCm: { width, height, depth },
      compressibility: draft.compressibility,
      confidence: draft.volumeConfidence,
    });
  }

  return {
    size: draft.size,
    weight: parseFloat(draft.weight) || undefined,
    color: draft.color,
    material: draft.material,
    volumeEstimate,
    orientation: normalizeItemOrientation(draft.orientation),
  };
};

type PhysicalSectionFormFieldsProps = {
  draft: PhysicalDraft;
  onChange: (draft: PhysicalDraft) => void;
  className?: string;
};

const COMPRESSIBILITY_OPTIONS_WITH_PLACEHOLDER = [
  { value: '' as VolumeCompressibility | '', label: 'Select…' },
  ...VOLUME_COMPRESSIBILITY_OPTIONS,
] as const;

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

      <div className="space-y-3">
        <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
          <BoxIcon className="size-3.5 shrink-0" aria-hidden="true" />
          Dimensions & Volume
        </span>
        <div className="grid grid-cols-3 gap-2">
          <TextField
            label="Width (cm)"
            type="number"
            step="0.1"
            value={draft.dimensionWidth}
            onChange={(dimensionWidth) => onChange({ ...draft, dimensionWidth })}
            testId="item-physical-edit-dimension-width"
          />
          <TextField
            label="Height (cm)"
            type="number"
            step="0.1"
            value={draft.dimensionHeight}
            onChange={(dimensionHeight) => onChange({ ...draft, dimensionHeight })}
            testId="item-physical-edit-dimension-height"
          />
          <TextField
            label="Depth (cm)"
            type="number"
            step="0.1"
            value={draft.dimensionDepth}
            onChange={(dimensionDepth) => onChange({ ...draft, dimensionDepth })}
            testId="item-physical-edit-dimension-depth"
          />
        </div>
        <SelectField
          label="Orientation"
          value={draft.orientation}
          onChange={(orientation) => onChange({ ...draft, orientation })}
          options={ITEM_ORIENTATION_OPTIONS}
          testId="item-physical-edit-orientation-select"
        />
        <SelectField
          label="Compressibility"
          value={draft.compressibility}
          onChange={(compressibility) => onChange({ ...draft, compressibility })}
          options={COMPRESSIBILITY_OPTIONS_WITH_PLACEHOLDER}
          testId="item-physical-edit-compressibility"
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
