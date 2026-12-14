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
    notes: [
      {
        text: `A ${name.toLowerCase()}.`,
        source: 'recognition',
        relatedItemId: null,
        createdAt: now,
      },
    ],
    functions: [],
    colors: ['black'],
    // Local midnight, as the editor's date input writes it, so that a save sends it back as it was
    purchaseDate: new Date(2024, 4, 1).getTime(),
    purchasePrice: 20,
    annualUpkeep: 0,
    daysBetweenUses: 7,
    quantity: 1,
    storedIn: '',
    isContainer: false,
    category: 'other',
    mark: null,
    photoVersion: null,
    ...fields,
  };
};
