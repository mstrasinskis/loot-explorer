import type React from 'react';
import { v4 as uuidv4 } from 'uuid';
import { DEFAULT_DAYS_BETWEEN_USES } from '../../../item/daysBetweenUses';
import type { UnsavedItem } from '../../../item/itemApi';
import type { ItemFunction } from '../../../item/itemFunction';
import type { Note } from '../../../item/note';
import type { Item } from '../../../item/itemTypes';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../../item/itemPurchaseDate';
import { boxInCrop, cropImage, imageSize, resizeImage } from '../../../utils/imageUtils';
import type { DetectedItem } from '../recognitionApi';
import type { PendingItem } from './types';

const normalizeBaseName = (name: string): string => {
  const normalized = name.trim().replace(/\s+/g, ' ');
  return normalized || 'item';
};

const clampPercent = (value: number): number => Math.max(0, Math.min(100, value));

/** Where an item's marker sits on the photo: the centre of its box, in percent of the photo. */
export const getDetectionCenterStyle = (
  box_2d: [number, number, number, number],
): React.CSSProperties => {
  const [ymin, xmin, ymax, xmax] = box_2d;

  return {
    top: `${clampPercent((ymin + ymax) / 20)}%`,
    left: `${clampPercent((xmin + xmax) / 20)}%`,
  };
};

// The embedding template's fields, for the duplicate check, keyed by the pending item's ID
export const toUnsavedItem = (item: PendingItem): UnsavedItem => ({
  key: item.id,
  name: item.name,
  category: item.category,
  colors: item.colors,
  notes: item.notes.map((note) => note.text),
});

const resolveDetectedItemNames = (
  detectedItems: DetectedItem[],
  existingItems: Pick<Item, 'name'>[],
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
  existingItems: Pick<Item, 'name'>[],
): Promise<PendingItem[]> => {
  const resolvedNames = resolveDetectedItemNames(detectedItems, existingItems);
  const { width, height } = await imageSize(originalPhoto);

  return Promise.all(
    detectedItems.map(async (item, index): Promise<PendingItem> => {
      const croppedPhoto = await cropImage(originalPhoto, item.box_2d);
      return {
        ...item,
        id: uuidv4(),
        name: resolvedNames[index],
        notes: item.notes.map(
          (text): Note => ({ text, source: 'recognition', relatedItemId: null }),
        ),
        functions: item.functions.map((text): ItemFunction => ({ text, source: 'recognition' })),
        croppedPhoto: await resizeImage(croppedPhoto),
        photoBeforeBlur: null,
        photoBox: boxInCrop(item.box_2d, width, height),
        // What recognition does not tell. The editor offers no container to a pending item.
        purchaseDate: UNKNOWN_PURCHASE_DATE_VALUE,
        annualUpkeep: 0,
        daysBetweenUses: DEFAULT_DAYS_BETWEEN_USES,
        storedIn: '',
        isContainer: false,
        mark: null,
        ignored: false,
      };
    }),
  );
};
