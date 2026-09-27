import type { Item } from '../../../itemTypes';
import { isItemColor } from '../../../itemColor';
import {
  DEFAULT_ITEM_COLOR,
  ITEM_MATERIALS,
  type ItemColor,
  type ItemMaterial,
} from '../itemFormSchema';
import {
  DEFAULT_VOLUME_ESTIMATE,
  hasVolumeDimensions,
  normalizeItemVolumeEstimate,
  type ItemVolumeEstimate,
  type VolumeCompressibility,
} from '../../../itemVolumeEstimate';

export type PhysicalDraft = {
  weight: string;
  color: ItemColor;
  material: ItemMaterial;
  dimensionWidth: string;
  dimensionHeight: string;
  dimensionDepth: string;
  compressibility: VolumeCompressibility | '';
  volumeConfidence: number;
};

const isItemMaterial = (value: string): value is ItemMaterial =>
  (ITEM_MATERIALS as readonly string[]).includes(value);

export const buildPhysicalDraft = (
  item: Pick<Item, 'weight' | 'color' | 'material' | 'volumeEstimate'>,
): PhysicalDraft => {
  const ve = item.volumeEstimate;
  return {
    weight: item.weight > 0 ? item.weight.toString() : '',
    color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
    material: isItemMaterial(item.material) ? item.material : 'mixed',
    dimensionWidth: hasVolumeDimensions(ve) ? ve.dimensionsCm.width.toString() : '',
    dimensionHeight: hasVolumeDimensions(ve) ? ve.dimensionsCm.height.toString() : '',
    dimensionDepth: hasVolumeDimensions(ve) ? ve.dimensionsCm.depth.toString() : '',
    compressibility: hasVolumeDimensions(ve) ? ve.compressibility : '',
    volumeConfidence: hasVolumeDimensions(ve) ? ve.confidence : 0.5,
  };
};

export const physicalDraftToUpdates = (
  draft: PhysicalDraft,
): {
  weight: number;
  color: ItemColor;
  material: ItemMaterial;
  volumeEstimate: ItemVolumeEstimate;
} => {
  const width = parseFloat(draft.dimensionWidth);
  const height = parseFloat(draft.dimensionHeight);
  const depth = parseFloat(draft.dimensionDepth);
  const hasValidDimensions = width > 0 && height > 0 && depth > 0 && draft.compressibility !== '';

  const volumeEstimate = hasValidDimensions
    ? normalizeItemVolumeEstimate({
        dimensionsCm: { width, height, depth },
        compressibility: draft.compressibility,
        confidence: draft.volumeConfidence,
      })
    : DEFAULT_VOLUME_ESTIMATE;

  return {
    weight: parseFloat(draft.weight) || 0,
    color: draft.color,
    material: draft.material,
    volumeEstimate,
  };
};
