import type React from 'react';
import { v4 as uuidv4 } from 'uuid';
import {
  DEFAULT_ANNUAL_USAGE_FREQUENCY,
  normalizeAnnualUsageFrequency,
} from '../../../annualUsageFrequency';
import {
  DEFAULT_USAGE_FREQUENCY_INPUT,
  deriveUsageFrequencyInput,
  normalizeUsageFrequencyInput,
} from '../../../usageFrequencyInput';
import type { Item } from '../../../itemTypes';
import {
  DEFAULT_PURCHASE_DATE_INPUT,
  LEGACY_PURCHASE_DATE_INPUT,
  UNKNOWN_PURCHASE_DATE_VALUE,
  normalizePurchaseDateInput,
} from '../../../itemPurchaseDate';
import { getItemColorSwatchStyle, isItemColor, normalizeItemColor } from '../../../itemColor';
import { MAX_IMAGE_SIZE } from '../../../constants';
import { cropImage, resizeImage } from '../../../utils/imageUtils';
import { createDetectedSnapshot } from '../../../itemStore';
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import {
  NO_STORED_IN_CONTAINER,
  normalizeIsContainer,
  normalizeStoredIn,
} from '../../../itemStorageLocation';
import {
  DEFAULT_VOLUME_ESTIMATE,
  hasVolumeDimensions,
  normalizeItemVolumeEstimate,
  type ItemVolumeEstimate,
} from '../../../itemVolumeEstimate';
import { normalizeItemOrientation } from '../../../itemOrientation';
import {
  DEFAULT_ITEM_COLOR,
  DEFAULT_ITEM_SIZE,
  ITEM_MATERIALS,
  ITEM_SIZES,
  type ItemFormData,
  type ItemMaterial,
  type ItemSize,
} from '../../inventory/itemFormSchema';
import type { DetectedItem } from '../services/recognitionApi';
import type { PendingItem } from './types';

const buildVolumeEstimateFromFormData = (formData: ItemFormData): ItemVolumeEstimate => {
  const width = parseFloat(formData.dimensionWidth);
  const height = parseFloat(formData.dimensionHeight);
  const depth = parseFloat(formData.dimensionDepth);
  if (!(width > 0 && height > 0 && depth > 0) || !formData.compressibility) {
    return DEFAULT_VOLUME_ESTIMATE;
  }
  return normalizeItemVolumeEstimate({
    dimensionsCm: { width, height, depth },
    compressibility: formData.compressibility,
    confidence: formData.volumeConfidence,
  });
};

const LIGHT_ITEM_COLORS = new Set([
  'white',
  'yellow',
  'beige',
  'silver',
  'gold',
  'transparent',
  'black and white',
  'multicolor',
]);

export const ITEM_BADGE_CORNER_TRANSLATE = 'translate(-23%, -23%)';
export const CAPTURE_SIMILAR_ITEM_THRESHOLD = 0.65;
export const CAPTURE_SIMILAR_ITEM_LIMIT = 3;

export const isItemMaterial = (value: string): value is ItemMaterial => {
  return (ITEM_MATERIALS as readonly string[]).includes(value);
};

const isCaptureItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value);
};

export const normalizeItemSize = (value: unknown): ItemSize => {
  if (typeof value !== 'string') return DEFAULT_ITEM_SIZE;

  const upperCaseValue = value.toUpperCase();
  if (!isCaptureItemSize(upperCaseValue)) return DEFAULT_ITEM_SIZE;

  return upperCaseValue;
};

const normalizeBaseName = (name: string): string => {
  const normalized = name.trim().replace(/\s+/g, ' ');
  return normalized || 'item';
};

export const getNormalizedFormValues = (formData: ItemFormData) => ({
  name: formData.name,
  description: formData.description.trim(),
  size: formData.size,
  tags: formData.tags
    .split(',')
    .map((tag) => tag.trim())
    .filter((tag) => tag !== ''),
  color: formData.color,
  material: formData.material,
  purchaseDate:
    formData.purchaseDateInput === 'unknown'
      ? UNKNOWN_PURCHASE_DATE_VALUE
      : parseDateInputValue(formData.purchaseDate),
  purchaseDateInput: formData.purchaseDateInput,
  purchasePrice: formData.isPresent ? 0 : parseFloat(formData.purchasePrice) || 0,
  annualUpkeep: normalizeAnnualUpkeep(Number(formData.annualUpkeep)),
  annualUsageFrequency: normalizeAnnualUsageFrequency(formData.annualUsageFrequency),
  usageFrequencyInput: normalizeUsageFrequencyInput(formData.usageFrequencyInput),
  storedIn: normalizeStoredIn(formData.storedIn),
  isContainer: normalizeIsContainer(formData.isContainer),
  isPresent: formData.isPresent,
  weight: parseFloat(formData.weight) || 0,
  volumeEstimate: buildVolumeEstimateFromFormData(formData),
  orientation: normalizeItemOrientation(formData.orientation),
});

export const getComparableFormValues = (formData: ItemFormData) => ({
  ...getNormalizedFormValues(formData),
  photo: formData.photo.trim(),
});

const clampPercent = (value: number): number => Math.max(0, Math.min(100, value));

export const getDetectionBoxStyle = (
  box_2d: [number, number, number, number],
): React.CSSProperties => {
  const [ymin, xmin, ymax, xmax] = box_2d;

  return {
    top: `${clampPercent(ymin / 10)}%`,
    left: `${clampPercent(xmin / 10)}%`,
    width: `${clampPercent((xmax - xmin) / 10)}%`,
    height: `${clampPercent((ymax - ymin) / 10)}%`,
  };
};

export const getItemIndexBadgeStyle = (color: unknown): React.CSSProperties => {
  const normalizedColor = normalizeItemColor(color);
  const isLightColor = LIGHT_ITEM_COLORS.has(normalizedColor);

  return {
    ...getItemColorSwatchStyle(normalizedColor),
    color: isLightColor ? '#0f172a' : '#ffffff',
    textShadow: isLightColor ? '0 1px 1px rgba(255,255,255,0.9)' : '0 1px 1px rgba(0,0,0,0.35)',
  };
};

export const toComparableItem = (item: PendingItem): Item => ({
  id: item.id,
  creationTime: 0,
  lastEditedTime: 0,
  name: item.name,
  description: item.description,
  size: item.size,
  tags: item.tags,
  color: item.color,
  material: item.material,
  purchaseDate: item.purchaseDate,
  purchaseDateInput: item.purchaseDateInput,
  purchasePrice: item.purchasePrice || 0,
  annualUpkeep: item.annualUpkeep,
  annualUsageFrequency: item.annualUsageFrequency,
  usageFrequencyInput: item.usageFrequencyInput,
  storedIn: item.storedIn,
  isContainer: item.isContainer,
  isPresent: item.isPresent === true,
  category: item.category,
  weight: item.weight,
  volumeEstimate: item.volumeEstimate,
  orientation: item.orientation,
  detected: item.detected,
});

const resolveDetectedItemNames = (
  detectedItems: DetectedItem[],
  existingItems: Item[],
): string[] => {
  const existingNames = new Set(
    existingItems.map((existingItem) => normalizeBaseName(existingItem.name).toLowerCase()),
  );
  const takenNames = new Set(existingNames);
  const groupedIndexes = new Map<string, number[]>();
  const canonicalNames = new Map<string, string>();

  for (let index = 0; index < detectedItems.length; index += 1) {
    const baseName = normalizeBaseName(detectedItems[index].name);
    const key = baseName.toLowerCase();
    if (!groupedIndexes.has(key)) groupedIndexes.set(key, []);
    groupedIndexes.get(key)?.push(index);
    if (!canonicalNames.has(key)) canonicalNames.set(key, baseName);
  }

  const resolvedNames = Array.from({ length: detectedItems.length }, () => 'item');
  for (const [key, indexes] of groupedIndexes.entries()) {
    const baseName = canonicalNames.get(key) || 'item';
    const hasExistingBaseName = existingNames.has(key);
    const needsSuffixes = indexes.length > 1 || hasExistingBaseName;

    if (!needsSuffixes) {
      resolvedNames[indexes[0]] = baseName;
      takenNames.add(baseName.toLowerCase());
      continue;
    }

    let suffix = hasExistingBaseName ? 2 : 1;
    for (const itemIndex of indexes) {
      let candidate = `${baseName} ${suffix}`;
      while (takenNames.has(candidate.toLowerCase())) {
        suffix += 1;
        candidate = `${baseName} ${suffix}`;
      }
      resolvedNames[itemIndex] = candidate;
      takenNames.add(candidate.toLowerCase());
      suffix += 1;
    }
  }

  return resolvedNames;
};

export const buildPendingItems = async (
  detectedItems: DetectedItem[],
  originalPhoto: string,
  // A detected item that shares a name with one of these gets a number.
  existingItems: Item[],
): Promise<PendingItem[]> => {
  const resolvedNames = resolveDetectedItemNames(detectedItems, existingItems);

  return Promise.all(
    detectedItems.map(async (item, index) => {
      const croppedPhoto = await cropImage(originalPhoto, item.box_2d);
      const itemPhoto = await resizeImage(croppedPhoto, MAX_IMAGE_SIZE);
      const itemValues = {
        ...item,
        name: resolvedNames[index],
        description: item.description || '',
        size: normalizeItemSize(item.size),
        tags: item.tags,
        color: item.color,
        material: item.material,
        weight: item.weight,
      };

      return {
        ...itemValues,
        id: uuidv4(),
        croppedPhoto: itemPhoto,
        purchaseDate: UNKNOWN_PURCHASE_DATE_VALUE,
        purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
        annualUpkeep: 0,
        annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
        usageFrequencyInput: DEFAULT_USAGE_FREQUENCY_INPUT,
        storedIn: NO_STORED_IN_CONTAINER,
        isContainer: false,
        isPresent: false,
        ignored: false,
        detected: createDetectedSnapshot({
          id: '',
          creationTime: 0,
          lastEditedTime: 0,
          purchaseDate: 0,
          purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
          annualUpkeep: 0,
          annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
          usageFrequencyInput: DEFAULT_USAGE_FREQUENCY_INPUT,
          storedIn: NO_STORED_IN_CONTAINER,
          isContainer: false,
          isPresent: false,
          thumbnail: undefined,
          ...itemValues,
        }),
      };
    }),
  );
};

export const toEditingFormData = (item: PendingItem): ItemFormData => {
  const ve = item.volumeEstimate;
  return {
    name: item.name,
    description: item.description || '',
    size: normalizeItemSize(item.size),
    tags: item.tags.join(', '),
    color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
    material: isItemMaterial(item.material) ? item.material : 'mixed',
    purchaseDate:
      item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE ? '' : toDateInputValue(item.purchaseDate),
    purchaseDateInput:
      item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE
        ? 'unknown'
        : normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
    purchasePrice: (item.purchasePrice || 0).toString(),
    annualUpkeep: normalizeAnnualUpkeep(item.annualUpkeep).toString(),
    annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
    usageFrequencyInput: deriveUsageFrequencyInput(item),
    storedIn: normalizeStoredIn(item.storedIn),
    isContainer: normalizeIsContainer(item.isContainer),
    isPresent: item.isPresent === true,
    weight: item.weight > 0 ? item.weight.toString() : '',
    photo: item.croppedPhoto,
    dimensionWidth: hasVolumeDimensions(ve) ? ve.dimensionsCm.width.toString() : '',
    dimensionHeight: hasVolumeDimensions(ve) ? ve.dimensionsCm.height.toString() : '',
    dimensionDepth: hasVolumeDimensions(ve) ? ve.dimensionsCm.depth.toString() : '',
    compressibility: hasVolumeDimensions(ve) ? ve.compressibility : '',
    volumeConfidence: hasVolumeDimensions(ve) ? ve.confidence : 0.5,
    orientation: normalizeItemOrientation(item.orientation),
  };
};
