import { randomUUID } from 'node:crypto';
import type { components } from '../../src/api/schema.gen';

type ApiItem = components['schemas']['Item'];

/** A stored item as the API returns it, with an ID of its own. */
export const makeApiItem = (name: string, fields: Partial<ApiItem> = {}): ApiItem => {
  const now = Date.now();
  return {
    id: randomUUID(),
    creationTime: now,
    lastEditedTime: now,
    name,
    description: `A ${name.toLowerCase()}.`,
    tags: [],
    colors: ['black'],
    material: 'plastic',
    purchaseDate: -1,
    purchasePrice: 20,
    annualUpkeep: 0,
    daysBetweenUses: 7,
    storedIn: '',
    isContainer: false,
    category: 'other',
    weight: 0.5,
    dimensionsCm: { width: 0, height: 0, depth: 0 },
    thumbnail: null,
    ...fields,
  };
};
