import { randomUUID } from 'node:crypto';
import type { components } from '../../src/api/schema.gen';

type ApiItem = components['schemas']['Item'];

/** A stored item as the API returns it, with an ID of its own. */
export const makeApiItem = (name: string, fields: Partial<ApiItem> = {}): ApiItem => {
  const now = Date.now();
  const item: Omit<ApiItem, 'detected'> = {
    id: randomUUID(),
    creationTime: now,
    lastEditedTime: now,
    name,
    description: `A ${name.toLowerCase()}.`,
    longDescription: null,
    size: 'M',
    tags: [],
    color: 'black',
    material: 'plastic',
    purchaseDate: -1,
    purchaseDateInput: 'unknown',
    purchasePrice: 20,
    annualUpkeep: 0,
    annualUsageFrequency: 7,
    usageFrequencyInput: { mode: 'stable' },
    storedIn: '',
    isContainer: false,
    isPresent: false,
    category: 'other',
    weight: 0.5,
    volumeEstimate: {
      dimensionsCm: { width: 0, height: 0, depth: 0 },
      compressibility: 'none',
      confidence: 0,
    },
    orientation: 'neutral',
    thumbnail: null,
    ...fields,
  };
  return {
    detected: {
      name: item.name,
      description: item.description,
      longDescription: item.longDescription,
      size: item.size,
      tags: item.tags,
      color: item.color,
      material: item.material,
      category: item.category,
      weight: item.weight,
      orientation: item.orientation,
    },
    ...item,
  };
};
