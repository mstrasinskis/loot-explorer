import type React from 'react';
import { v4 as uuidv4 } from 'uuid';
import { DEFAULT_ANNUAL_USAGE_FREQUENCY } from '../../../annualUsageFrequency';
import { DEFAULT_USAGE_FREQUENCY_INPUT } from '../../../usageFrequencyInput';
import type { UnsavedItem } from '../../../api/searchApi';
import type { Item } from '../../../itemTypes';
import {
  DEFAULT_PURCHASE_DATE_INPUT,
  UNKNOWN_PURCHASE_DATE_VALUE,
} from '../../../itemPurchaseDate';
import { getItemColorSwatchStyle, normalizeItemColor } from '../../../itemColor';
import { MAX_IMAGE_SIZE } from '../../../constants';
import { cropImage, resizeImage } from '../../../utils/imageUtils';
import { createDetectedSnapshot } from '../../../itemStore';
import { NO_STORED_IN_CONTAINER } from '../../../itemStorageLocation';
import { DEFAULT_ITEM_SIZE, ITEM_SIZES, type ItemSize } from '../../inventory/itemFormSchema';
import type { DetectedItem } from '../services/recognitionApi';
import type { PendingItem } from './types';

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

// The embedding template's fields, for the duplicate check, keyed by the pending item's ID
export const toUnsavedItem = (item: PendingItem): UnsavedItem => ({
  key: item.id,
  name: item.name,
  description: item.description,
  longDescription: item.longDescription,
  category: item.category,
  tags: item.tags,
  color: item.color,
  material: item.material,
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
